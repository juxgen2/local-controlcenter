# PROGRESS

- **Lot 1 — Découverte et interface** : ✅ fait. Scanner psutil (par processus, fallback lsof), regroupement par PID, auto-registre SQLite, Docker CLI (graceful si daemon arrêté), dashboard/Overview/Services/Ports/Docker, scan auto 5 s, garde CSRF par origine.
- **Lot 2 — Contrôle** : en cours. Registre CRUD, Start/Stop/Restart natif + Docker, conflits de ports, logs, protection anti-auto-arrêt.
- **Lot 3 — Finalisation** : à venir. Favoris/recherche/filtres (déjà partiels), scripts install/start/stop, LaunchAgent, tests, README.