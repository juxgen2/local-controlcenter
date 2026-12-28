#!/bin/bash
# Arrête Studio Control proprement (SIGTERM, puis SIGKILL si besoin).
set -euo pipefail
cd "$(dirname "$0")"
PIDFILE="data/studio-control.pid"

if [ ! -f "$PIDFILE" ]; then
  PORT="${STUDIO_CONTROL_PORT:-8765}"
  PID="$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null | head -1 || true)"
  if [ -z "$PID" ]; then
    echo "Studio Control n'est pas en cours d'exécution (fichier PID absent)."
    exit 0
  fi
  CMD="$(ps -p "$PID" -o command= || true)"
  case "$CMD" in
    *studio_control*|*studio-control*)
      echo "Fichier PID absent, arrêt du processus Studio Control $PID."
      ;;
    *)
      echo "Fichier PID absent. Le port $PORT est occupé par un autre processus ($PID) : $CMD"
      echo "Aucun arrêt effectué."
      exit 1
      ;;
  esac
else
  PID="$(cat "$PIDFILE")"
fi
if ! kill -0 "$PID" 2>/dev/null; then
  echo "Processus $PID introuvable, nettoyage du fichier PID."
  rm -f "$PIDFILE"
  exit 0
fi
kill -TERM "$PID"
for _ in $(seq 1 10); do
  kill -0 "$PID" 2>/dev/null || break
  sleep 0.5
done
if kill -0 "$PID" 2>/dev/null; then
  echo "SIGTERM sans effet, envoi de SIGKILL…"
  kill -KILL "$PID"
fi
rm -f "$PIDFILE"
echo "Studio Control arrêté."
