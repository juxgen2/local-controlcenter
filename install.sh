#!/bin/bash
# Installation de Studio Control (Python natif via uv, aucun Docker requis).
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv introuvable. Installation depuis https://docs.astral.sh/uv/ :"
  echo "  curl -LsSf https://astral.sh/uv/install.sh | sh"
  exit 1
fi

python3 --version | grep -q "Python 3.12" || echo "Attention : Python 3.12 recommandé (uv installera sa propre copie si besoin)."

echo "→ Création de l'environnement .venv et installation des dépendances…"
uv sync --dev

mkdir -p data
echo "→ OK. Démarrage : ./start.sh (http://127.0.0.1:8765)"