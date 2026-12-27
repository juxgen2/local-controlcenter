# PROGRESS

- **Lot 1 — Découverte et interface** : ✅ fait. Scanner psutil (par processus, fallback lsof), regroupement par PID, auto-registre SQLite, Docker CLI (graceful si daemon arrêté), dashboard/Overview/Services/Ports/Docker, scan auto 5 s, garde CSRF par origine.
- **Lot 2 — Contrôle** : ✅ fait. Registre CRUD, Start/Stop/Restart natif (SIGTERM, vérification d'identité, auto-protection) + Docker/Compose, conflits de ports (scan frais), logs, verrou par service.
- **Lot 3 — Finalisation** : ✅ fait. Favoris (bascule ★), recherche/filtres/tri, `install.sh`/`start.sh`/`stop.sh`, LaunchAgent, 27 tests pytest verts, README.

Critères de validation : vérifiés (serveur Python réel démarré/arrêté/redémarré via l'API, conflit de port, persistance après redémarrage, Docker arrêté). Node.js : détection testée en unitaire (Node absent de la machine).