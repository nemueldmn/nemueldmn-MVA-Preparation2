"""Génération des emails de candidature.

Mode "claude" : lettre réellement personnalisée par offre via l'API Claude,
avec mise en cache du prompt (CV + consignes) pour réduire fortement le coût
sur un lot de dizaines de lettres.
Mode "template" : publipostage simple sans API (secours).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from pydantic import BaseModel

from .config import Config, ROOT

OUTBOX = ROOT / "outbox"


class Lettre(BaseModel):
    objet: str
    corps: str


SYSTEM_TEMPLATE = """Tu rédiges des emails de candidature pour une alternance en lean \
manufacturing / excellence opérationnelle, au nom du candidat décrit ci-dessous.

Règles impératives :
- Email court : 130 à 190 mots. Les recruteurs ne lisent pas plus.
- Objet précis : "Candidature alternance [intitulé] — [Prénom Nom]" ou mieux si le contexte s'y prête.
- Personnalisation RÉELLE : rattache 1 ou 2 éléments concrets du CV aux besoins visibles de \
l'offre ou au secteur de l'entreprise. Interdiction des généralités ("entreprise dynamique", \
"votre entreprise renommée").
- Ne JAMAIS inventer de faits : n'utilise que les informations du CV et de l'offre. Si l'offre \
donne peu de détails, appuie-toi sur le secteur d'activité de l'entreprise.
- Mentionne le rythme d'alternance et la formation : {formation}
- Ton : professionnel, direct, enthousiaste sans flagornerie. Vouvoiement.
- Termine par une proposition d'échange (appel ou entretien) et la signature complète.
- Signature : {nom_complet} — {telephone} — {email}{linkedin}

CV du candidat :
---
{cv}
---
"""

USER_TEMPLATE = """Offre à traiter :
- Entreprise : {entreprise}
- Intitulé : {titre}
- Ville : {ville}
- Type : {type_candidature}
- Description / secteur : {description}

Rédige l'email de candidature (objet + corps)."""


def _system_prompt(cfg: Config) -> str:
    cv_path = cfg.cv_markdown_path
    if not cv_path.exists():
        raise SystemExit(
            f"CV introuvable : {cv_path}. Copie profile/cv.example.md vers profile/cv.md "
            "et remplis-le avec ton parcours."
        )
    c = cfg.candidat
    linkedin = f" — {c.linkedin}" if c.linkedin else ""
    return SYSTEM_TEMPLATE.format(
        formation=c.formation,
        nom_complet=c.nom_complet,
        telephone=c.telephone,
        email=c.email,
        linkedin=linkedin,
        cv=cv_path.read_text(encoding="utf-8"),
    )


def generer_lettre_claude(client, cfg: Config, offre: sqlite3.Row, system_prompt: str) -> Lettre:
    spontanee = offre["source"] == "lba-spontanee"
    user_msg = USER_TEMPLATE.format(
        entreprise=offre["entreprise"],
        titre=offre["titre"],
        ville=offre["ville"] or "non précisée",
        type_candidature="candidature spontanée" if spontanee else "réponse à une offre publiée",
        description=(offre["description"] or "non fournie")[:4000],
    )
    response = client.messages.parse(
        model=cfg.generation.model,
        max_tokens=4096,
        thinking={"type": "adaptive"},
        # Le bloc system (consignes + CV) est identique pour toutes les offres :
        # le cache de prompt le facture ~0,1x à partir du 2e appel.
        system=[{
            "type": "text",
            "text": system_prompt,
            "cache_control": {"type": "ephemeral"},
        }],
        messages=[{"role": "user", "content": user_msg}],
        output_format=Lettre,
    )
    lettre = response.parsed_output
    if lettre is None:
        raise RuntimeError(f"Réponse non parsable pour l'offre #{offre['id']}")
    return lettre


def generer_lettre_template(cfg: Config, offre: sqlite3.Row) -> Lettre:
    """Secours sans API : correct mais générique. À relire d'autant plus attentivement."""
    c = cfg.candidat
    titre = offre["titre"]
    objet = (f"Candidature : {titre} — {c.nom_complet}"
             if "alternan" in titre.lower() or "apprenti" in titre.lower()
             else f"Candidature alternance {titre} — {c.nom_complet}")
    corps = (
        f"Madame, Monsieur,\n\n"
        f"Actuellement en formation ({c.formation}), je vous adresse ma candidature "
        f"pour une alternance en lean manufacturing au sein de {offre['entreprise']}"
        f"{' à ' + offre['ville'] if offre['ville'] else ''}.\n\n"
        f"Formé aux outils de l'amélioration continue (5S, VSM, SMED, Kaizen, résolution "
        f"de problèmes), je souhaite mettre ces compétences au service de votre performance "
        f"industrielle. Mon CV joint détaille mes projets et expériences.\n\n"
        f"Je serais ravi d'échanger avec vous lors d'un entretien.\n\n"
        f"Cordialement,\n{c.nom_complet}\n{c.telephone}\n{c.email}"
    )
    return Lettre(objet=objet, corps=corps)


def ecrire_brouillon(offre: sqlite3.Row, lettre: Lettre) -> Path:
    """Écrit le brouillon dans outbox/ pour relecture avant envoi."""
    OUTBOX.mkdir(exist_ok=True)
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in offre["entreprise"])[:40]
    path = OUTBOX / f"{offre['id']:05d}_{safe}.md"
    path.write_text(
        f"---\n"
        f"offre_id: {offre['id']}\n"
        f"entreprise: {offre['entreprise']}\n"
        f"titre: {offre['titre']}\n"
        f"destinataire: {offre['contact_email'] or 'A COMPLETER'}\n"
        f"url: {offre['url']}\n"
        f"score: {offre['score']}\n"
        f"---\n\n"
        f"# {lettre.objet}\n\n"
        f"{lettre.corps}\n",
        encoding="utf-8",
    )
    return path


def lire_brouillon(path: Path) -> tuple[dict, str, str]:
    """Relit un brouillon (front-matter, objet, corps) — l'utilisateur a pu l'éditer."""
    text = path.read_text(encoding="utf-8")
    _, fm, body = text.split("---", 2)
    meta = {}
    for line in fm.strip().splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    body = body.strip()
    lines = body.splitlines()
    objet = lines[0].lstrip("# ").strip()
    corps = "\n".join(lines[1:]).strip()
    return meta, objet, corps
