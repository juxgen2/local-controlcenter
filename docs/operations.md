# Exploitation

- Données : `data/studio-control.db`, logs `data/logs/`, backups `data/backups/`
- Secret admin : `data/admin.secret`
- Un scan de fond, un worker jobs, un worker auto-restart
- Redémarrage : `./stop.sh && ./start.sh`
- Ne pas copier la base à chaud sans l’API de backup SQLite
