#!/bin/bash
# Arrête Studio Control proprement (SIGTERM, puis SIGKILL si besoin).
set -euo pipefail
cd "$(dirname "$0")"
PIDFILE="data/studio-control.pid"

if [ ! -f "$PIDFILE" ]; then
  echo "Studio Control n'est pas en cours d'exécution (fichier PID absent)."
  exit 0
fi
PID="$(cat "$PIDFILE")"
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
