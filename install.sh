#!/usr/bin/env bash
# Installation en une commande (Mac / Linux). À lancer depuis la racine du dépôt :
#   bash install.sh
set -e

command -v python3 >/dev/null || { echo "❌ Python 3 introuvable. Installe-le : https://www.python.org/downloads/"; exit 1; }

echo "→ Création de l'environnement virtuel..."
python3 -m venv .venv
source .venv/bin/activate

echo "→ Installation des dépendances..."
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

echo "→ Création des fichiers de configuration (s'ils n'existent pas déjà)..."
[ -f config.yaml ]    || cp config.example.yaml config.yaml
[ -f .env ]           || cp .env.example .env
[ -f profile/cv.md ]  || cp profile/cv.example.md profile/cv.md

echo
echo "✅ Installation terminée. Il reste 3 fichiers à personnaliser :"
echo "   1. config.yaml     — coordonnées, ville, formation, quota"
echo "   2. .env            — clé API Anthropic + mot de passe d'application Gmail"
echo "   3. profile/cv.md   — TON parcours (qualité des lettres = qualité de ce fichier)"
echo "      + place ton CV PDF dans profile/cv.pdf"
echo
echo "Puis teste sans rien envoyer :"
echo "   source .venv/bin/activate"
echo "   python -m pipeline fetch && python -m pipeline score"
echo "   python -m pipeline draft --limit 5"
echo "   python -m pipeline send --dry-run"
