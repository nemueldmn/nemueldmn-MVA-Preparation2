# Installation en une commande (Windows PowerShell). À lancer depuis la racine du dépôt :
#   powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "❌ Python introuvable. Installe-le : https://www.python.org/downloads/ (coche 'Add to PATH')"
    exit 1
}

Write-Host "→ Création de l'environnement virtuel..."
python -m venv .venv
& .venv\Scripts\Activate.ps1

Write-Host "→ Installation des dépendances..."
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

Write-Host "→ Création des fichiers de configuration (s'ils n'existent pas déjà)..."
if (-not (Test-Path config.yaml))    { Copy-Item config.example.yaml config.yaml }
if (-not (Test-Path .env))           { Copy-Item .env.example .env }
if (-not (Test-Path profile\cv.md))  { Copy-Item profile\cv.example.md profile\cv.md }

Write-Host ""
Write-Host "✅ Installation terminée. Il reste 3 fichiers à personnaliser :"
Write-Host "   1. config.yaml     — coordonnées, ville, formation, quota"
Write-Host "   2. .env            — clé API Anthropic + mot de passe d'application Gmail"
Write-Host "   3. profile\cv.md   — TON parcours (qualité des lettres = qualité de ce fichier)"
Write-Host "      + place ton CV PDF dans profile\cv.pdf"
Write-Host ""
Write-Host "Puis teste sans rien envoyer :"
Write-Host "   .venv\Scripts\Activate.ps1"
Write-Host "   python -m pipeline fetch ; python -m pipeline score"
Write-Host "   python -m pipeline draft --limit 5"
Write-Host "   python -m pipeline send --dry-run"
