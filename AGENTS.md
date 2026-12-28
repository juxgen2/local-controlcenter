# Studio Control — instructions agents

Studio Control V2 est un control plane local macOS. Sources de vérité :

- `docs/cahier_des_charges_v2.md`
- `docs/ARCHITECTURE_V2.md`
- `docs/ROADMAP_V2.md`
- `docs/PROGRESS.md`

## Règles

- Un seul Mac Studio, exécution native Python. Docker n’est jamais obligatoire.
- Conserver FastAPI, SQLite, Vanilla JS.
- Ne jamais arrêter Hermes, AutoStudio, LM Studio, Althea ou un autre service réel pendant les tests.
- Ne jamais exposer de shell arbitraire aux agents.
- API et MCP : localhost uniquement.
- IA : LM Studio local uniquement. L’app doit fonctionner si LM Studio ou Docker est arrêté.
- Migrations non destructives. Backup SQLite via l’API `backup()`, jamais sur la base de production pendant les tests.
- Métadonnées manuelles > IA. Commandes, permissions et politiques agent : validation humaine.
- Toute route UI, V1, Docker, REST et MCP passe par le même moteur de permissions.
- Un token agent n’est jamais admin.
- Identité d’arrêt : PID + `create_time` + empreinte. Ne pas utiliser une commande redacted comme identité.
- Pas de Kubernetes, Redis, Celery, React, ni cluster.

## Reprise

Lire `docs/PROGRESS.md` et reprendre à la première mission non terminée. Mettre à jour ce fichier après chaque ensemble fonctionnel.

## Tests

```bash
uv sync --dev
uv run python -m pytest -q
```

Les tests de cycle de vie ne démarrent que des processus de test isolés (`python -m http.server` sur un port libre).
