#!/bin/bash
# Démarre Studio Control en arrière-plan (aucun terminal nécessaire).
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "Environnement .venv absent. Lancement de ./install.sh…"
  ./install.sh
fi

if [ -f data/studio-control.pid ] && kill -0 "$(cat data/studio-control.pid)" 2>/dev/null; then
  echo "Studio Control est déjà en cours d'exécution (PID $(cat data/studio-control.pid))."
  exit 0
fi

mkdir -p data
nohup uv run python -m studio_control >> data/studio-control.log 2>&1 &
echo "Studio Control démarré → http://127.0.0.1:${STUDIO_CONTROL_PORT:-8765}"
echo "Journal : data/studio-control.log · Arrêt : ./stop.sh"