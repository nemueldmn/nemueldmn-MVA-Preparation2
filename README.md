# Pipeline de candidatures — Alternance Lean Manufacturing

Système capable de préparer et d'envoyer **jusqu'à 100 candidatures pertinentes et
personnalisées par jour** pour une alternance en lean manufacturing / excellence
opérationnelle.

Chaîne complète :

```
fetch  ->  score  ->  draft  ->  review/approve  ->  send  ->  followup
(offres)   (tri lean)  (lettres IA)  (relecture)      (SMTP)     (relances)
```

- **Collecte** : API publique [La bonne alternance](https://labonnealternance.apprentissage.beta.gouv.fr)
  (offres publiées + entreprises qui recrutent des alternants, avec emails de contact),
  plus import CSV pour les offres repérées à la main (LinkedIn, Indeed, HelloWork…).
- **Scoring** : filtre lean (5S, VSM, SMED, Kaizen, amélioration continue, méthodes,
  production…) pour ne candidater que sur des offres réellement pertinentes.
- **Personnalisation** : chaque lettre est rédigée par l'API Claude à partir de **ton CV**
  et de l'offre (secteur, intitulé, ville) — pas un simple publipostage. Le CV est mis en
  cache côté API (prompt caching), donc un lot de 100 lettres coûte très peu.
- **Contrôle qualité** : les lettres sont écrites dans `outbox/` pour **relecture humaine**
  avant envoi. Tu peux les éditer librement, puis approuver.
- **Envoi** : SMTP (Gmail avec mot de passe d'application), quota journalier, pause
  aléatoire entre envois, déduplication (jamais deux fois la même entreprise/offre),
  CV en pièce jointe, suivi SQLite, relances automatiques après N jours.

## Installation

Après avoir cloné le dépôt, une seule commande :

```bash
bash install.sh          # Mac / Linux
```

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1   # Windows
```

Le script crée l'environnement virtuel, installe les dépendances et prépare
`config.yaml`, `.env` et `profile/cv.md` à partir des exemples. Il te reste à
personnaliser ces 3 fichiers (coordonnées, clé API Anthropic, identifiants SMTP,
ton parcours) et à placer ton CV PDF dans `profile/cv.pdf`.

<details>
<summary>Installation manuelle (équivalent)</summary>

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp config.example.yaml config.yaml     # personnalise coordonnées, ROME, quota…
cp .env.example .env                   # clé API Anthropic + identifiants SMTP
cp profile/cv.example.md profile/cv.md # remplace par TON parcours (crucial !)
# place aussi ton CV PDF dans profile/cv.pdf
```
</details>

## Utilisation quotidienne

```bash
python -m pipeline fetch                 # collecte les offres (ou --csv offres.csv)
python -m pipeline score                 # tri lean, écarte le hors-sujet
python -m pipeline draft --limit 100     # génère les lettres dans outbox/
python -m pipeline review                # liste les brouillons
# ... relis/édite les fichiers outbox/*.md (le destinataire est dans l'en-tête) ...
python -m pipeline approve --all         # ou --id 12 15 18
python -m pipeline send --dry-run        # répétition générale
python -m pipeline send                  # envoi réel, plafonné au quota
python -m pipeline followup              # relance les candidatures > 10 jours
python -m pipeline stats                 # tableau de bord
```

Format du CSV d'import (`offres.csv`) :

```csv
entreprise,titre,ville,email,url,description
Safran,Alternance amélioration continue,Colombes,recrutement@exemple.fr,https://...,Chantiers 5S et SMED
```

## Conseils importants (lis-moi vraiment)

1. **100/jour est un plafond, pas un objectif.** 20 candidatures vraiment ciblées et
   relues battent 100 candidatures expédiées à l'aveugle. Le mode relecture existe
   pour ça — garde-le.
2. **Gmail limite ~500 emails/jour** (compte perso), mais envoyer 100 emails froids/jour
   depuis une adresse neuve peut te faire classer en spam. Monte en charge progressivement
   (20 → 50 → 100) et garde les pauses entre envois activées.
3. **Le CV `profile/cv.md` est le cœur du système** : la qualité de personnalisation
   des lettres dépend directement de sa précision (chiffres, chantiers lean menés, outils).
4. Les offres sans email de contact sont marquées `skipped` avec l'URL pour postuler
   manuellement via le site — ne les perds pas, ce sont souvent les meilleures.
5. Réponds vite à tout retour : le suivi (`stats`, base `data/candidatures.db`) est là
   pour que rien ne tombe dans les trous.

## Coût API estimé

Avec le prompt caching, ~100 lettres/jour ≈ quelques dizaines de centimes à quelques
euros par jour selon le modèle configuré (`generation.model` dans `config.yaml`).
Le mode `template` (sans API) reste disponible en secours.
