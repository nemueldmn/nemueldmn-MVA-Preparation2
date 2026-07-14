"""CLI du pipeline : python -m pipeline <commande>.

Flux quotidien type :
    python -m pipeline fetch            # collecte des offres
    python -m pipeline score            # scoring lean + filtrage
    python -m pipeline draft --limit 100
    # -> relire / corriger les fichiers dans outbox/
    python -m pipeline approve --all
    python -m pipeline send             # envoi plafonné au quota journalier
    python -m pipeline followup         # relances
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path

from . import db
from .config import load_config
from .scoring import score_offre
from . import generation, sources
from .sender import Envoyeur


def cmd_fetch(args) -> None:
    cfg = load_config()
    conn = db.connect()
    offres: list[dict] = []
    if args.csv:
        offres += sources.fetch_csv(Path(args.csv))
        print(f"CSV : {len(offres)} offres lues.")
    else:
        try:
            offres += sources.fetch_labonnealternance(cfg)
            print(f"La bonne alternance : {len(offres)} offres/entreprises récupérées.")
        except Exception as e:
            print(f"⚠ Échec La bonne alternance ({e}).")
            print("  Utilise l'import CSV en secours : python -m pipeline fetch --csv offres.csv")
            return
    nouvelles = sum(db.upsert_offre(conn, o) for o in offres)
    print(f"{nouvelles} nouvelles offres ajoutées ({len(offres) - nouvelles} doublons ignorés).")


def cmd_score(args) -> None:
    cfg = load_config()
    conn = db.connect()
    retenues = ecartees = 0
    for offre in db.offres_par_statut(conn, "new"):
        s = score_offre(offre["titre"], offre["description"])
        if s >= cfg.recherche.score_minimum:
            db.maj_statut(conn, offre["id"], "scored", score=s)
            retenues += 1
        else:
            db.maj_statut(conn, offre["id"], "skipped", score=s, motif_skip="score trop bas")
            ecartees += 1
    print(f"Scoring : {retenues} offres retenues (score >= {cfg.recherche.score_minimum}), {ecartees} écartées.")


def cmd_draft(args) -> None:
    cfg = load_config()
    conn = db.connect()
    offres = db.offres_par_statut(conn, "scored", limit=args.limit)
    if not offres:
        print("Aucune offre à traiter (lance d'abord fetch puis score).")
        return

    client = None
    system_prompt = None
    if cfg.generation.mode == "claude":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("ANTHROPIC_API_KEY manquante (.env) — ou passe generation.mode à 'template'.")
        import anthropic
        client = anthropic.Anthropic()
        system_prompt = generation._system_prompt(cfg)

    ok = 0
    for offre in offres:
        if not offre["contact_email"]:
            db.maj_statut(conn, offre["id"], "skipped", motif_skip="pas d'email de contact")
            print(f"  #{offre['id']} {offre['entreprise']} — pas d'email de contact, ignorée "
                  f"(postule via {offre['url'] or 'le site de l’entreprise'}).")
            continue
        try:
            if client:
                lettre = generation.generer_lettre_claude(client, cfg, offre, system_prompt)
            else:
                lettre = generation.generer_lettre_template(cfg, offre)
        except Exception as e:
            print(f"  #{offre['id']} {offre['entreprise']} — échec génération : {e}")
            continue
        path = generation.ecrire_brouillon(offre, lettre)
        db.maj_statut(conn, offre["id"], "drafted", lettre_path=str(path))
        ok += 1
        print(f"  #{offre['id']} {offre['entreprise']} ({offre['score']}) -> {path.name}")
    print(f"\n{ok} brouillons écrits dans outbox/. Relis-les (et corrige-les) avant d'approuver.")


def cmd_review(args) -> None:
    conn = db.connect()
    brouillons = db.offres_par_statut(conn, "drafted")
    if not brouillons:
        print("Aucun brouillon en attente.")
        return
    print(f"{len(brouillons)} brouillons en attente de relecture :\n")
    for o in brouillons:
        print(f"  #{o['id']:>4}  score {o['score']:>3}  {o['entreprise']} — {o['titre']}")
        print(f"        -> {o['lettre_path']}")
    print("\nApprouve avec : python -m pipeline approve --id N  (ou --all)")


def cmd_approve(args) -> None:
    conn = db.connect()
    if args.id:
        cibles = [o for o in db.offres_par_statut(conn, "drafted") if o["id"] in args.id]
    elif args.all:
        cibles = db.offres_par_statut(conn, "drafted")
    else:
        raise SystemExit("Précise --id N [N...] ou --all.")
    for o in cibles:
        db.maj_statut(conn, o["id"], "approved")
    print(f"{len(cibles)} candidatures approuvées, prêtes à l'envoi.")


def cmd_send(args) -> None:
    cfg = load_config()
    conn = db.connect()
    deja = db.envois_du_jour(conn)
    reste = cfg.envoi.quota_journalier - deja
    if reste <= 0:
        print(f"Quota journalier atteint ({deja}/{cfg.envoi.quota_journalier}). Reviens demain.")
        return

    approuvees = db.offres_par_statut(conn, "approved", limit=min(reste, args.limit or reste))
    if not approuvees:
        print("Rien à envoyer (approuve d'abord des brouillons).")
        return

    print(f"Envoi de {len(approuvees)} candidatures "
          f"(quota restant aujourd'hui : {reste}/{cfg.envoi.quota_journalier})"
          + (" — DRY-RUN" if args.dry_run else "") + "\n")

    envoyeur = Envoyeur(cfg, dry_run=args.dry_run)
    envoyes = 0
    try:
        for o in approuvees:
            meta, objet, corps = generation.lire_brouillon(Path(o["lettre_path"]))
            destinataire = meta.get("destinataire", "")
            if not destinataire or destinataire == "A COMPLETER":
                print(f"  #{o['id']} {o['entreprise']} — destinataire manquant dans le brouillon, sautée.")
                continue
            print(f"  #{o['id']} {o['entreprise']} -> {destinataire}")
            envoyeur.envoyer(destinataire, objet, corps)
            if not args.dry_run:
                db.maj_statut(conn, o["id"], "sent",
                              envoye_le=datetime.now().isoformat(timespec="seconds"))
            envoyes += 1
    finally:
        envoyeur.fermer()
    print(f"\n{envoyes} candidatures envoyées." + (" (dry-run : rien n'est parti)" if args.dry_run else ""))


def cmd_followup(args) -> None:
    cfg = load_config()
    conn = db.connect()
    cibles = db.a_relancer(conn, cfg.envoi.relance_apres_jours)
    if not cibles:
        print("Aucune relance à faire.")
        return
    print(f"{len(cibles)} relances à envoyer" + (" — DRY-RUN" if args.dry_run else "") + "\n")
    envoyeur = Envoyeur(cfg, dry_run=args.dry_run)
    try:
        for o in cibles:
            meta, objet, _ = generation.lire_brouillon(Path(o["lettre_path"]))
            destinataire = meta.get("destinataire", "")
            if not destinataire:
                continue
            corps = (
                f"Madame, Monsieur,\n\n"
                f"Je me permets de revenir vers vous au sujet de ma candidature du "
                f"{o['envoye_le'][:10]} pour une alternance en lean manufacturing "
                f"({o['titre']}). Je reste très motivé à l'idée de rejoindre "
                f"{o['entreprise']} et disponible pour un échange à votre convenance.\n\n"
                f"Cordialement,\n{cfg.candidat.nom_complet}\n{cfg.candidat.telephone}\n{cfg.candidat.email}"
            )
            print(f"  #{o['id']} {o['entreprise']} -> {destinataire}")
            envoyeur.envoyer(destinataire, f"Re: {objet}", corps)
            if not args.dry_run:
                db.maj_statut(conn, o["id"], "sent",
                              relance_le=datetime.now().isoformat(timespec="seconds"))
    finally:
        envoyeur.fermer()


def cmd_stats(args) -> None:
    conn = db.connect()
    s = db.stats(conn)
    total = sum(s.values())
    print(f"Total offres suivies : {total}")
    for statut in ("new", "scored", "drafted", "approved", "sent", "skipped"):
        if statut in s:
            print(f"  {statut:<10} {s[statut]}")
    print(f"Envois aujourd'hui : {db.envois_du_jour(conn)}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="pipeline", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("fetch", help="collecter les offres")
    p.add_argument("--csv", help="importer depuis un CSV au lieu de l'API")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("score", help="scorer et filtrer les offres")
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("draft", help="générer les brouillons de lettres")
    p.add_argument("--limit", type=int, default=100)
    p.set_defaults(func=cmd_draft)

    p = sub.add_parser("review", help="lister les brouillons à relire")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("approve", help="approuver des brouillons")
    p.add_argument("--id", type=int, nargs="+")
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("send", help="envoyer les candidatures approuvées")
    p.add_argument("--limit", type=int)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_send)

    p = sub.add_parser("followup", help="relancer les candidatures sans réponse")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_followup)

    p = sub.add_parser("stats", help="état du pipeline")
    p.set_defaults(func=cmd_stats)

    args = parser.parse_args()
    args.func(args)
