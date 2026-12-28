# Studio Control

Centre de contrôle local des services d’un Mac Studio (Apple Silicon).
Découverte des projets et services, descriptions IA via LM Studio, permissions,
API REST, MCP, health checks et contrôle Start / Stop / Restart — en **Python natif**,
sans Docker obligatoire.

Point de restauration V1 : commit `ae29654` sur `main`. Développement V2 : branche `v2`.

## Démarrage rapide

```bash
./install.sh
./start.sh
# → http://127.0.0.1:8765
./stop.sh
```

## Fonctionnalités V2

- Inventaire projets / services / processus / endpoints
- Scan runtime + scan disque configurable
- Noms et descriptions, regroupement par projet
- Analyse LM Studio à partir de la documentation locale
- Permissions et politique agent restrictive par défaut
- Cycle de vie unique, identité PID + create_time
- API `/api/v1` et MCP `/mcp`
- Health, diagnostic, auto-restart désactivé par défaut
- Journal d’audit, Settings, Activity

Voir `docs/PROGRESS.md`, `docs/ARCHITECTURE_V2.md` et `docs/cahier_des_charges_v2.md`.

## Tests

```bash
uv sync --dev
uv run python -m pytest -q
```

Les tests ne doivent jamais arrêter les services réels de la machine.
