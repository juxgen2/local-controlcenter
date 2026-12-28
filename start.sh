#!/bin/bash
# Démarre Studio Control en arrière-plan (aucun terminal nécessaire).
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "Environnement .venv absent. Lancement de ./install.sh…"
  ./install.sh
fi

PORT="${STUDIO_CONTROL_PORT:-8765}"

if [ -f data/studio-control.pid ] && kill -0 "$(cat data/studio-control.pid)" 2>/dev/null; then
  echo "Studio Control est déjà en cours d'exécution (PID $(cat data/studio-control.pid))."
  exit 0
fi

if command -v lsof >/dev/null 2>&1; then
  OCCUPIER="$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null | head -1 || true)"
  if [ -n "$OCCUPIER" ]; then
    echo "Le port $PORT est déjà occupé par le PID $OCCUPIER :"
    ps -p "$OCCUPIER" -o pid=,command= || true
    echo "Studio Control n'a pas été démarré. Libérez le port, puis relancez ./start.sh"
    exit 1
  fi
fi

mkdir -p data
nohup uv run python -m studio_control >> data/studio-control.log 2>&1 &
disown || true
sleep 1
if ! kill -0 "$(cat data/studio-control.pid)" 2>/dev/null; then
  echo "Échec du démarrage. Voir data/studio-control.log"
  exit 1
fi
echo "Studio Control démarré → http://127.0.0.1:${PORT}"
echo "Journal : data/studio-control.log · Arrêt : ./stop.sh"