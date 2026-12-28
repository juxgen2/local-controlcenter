# Architecture Studio Control V2

## Cible

Un processus FastAPI sur `127.0.0.1`, SQLite WAL, UI vanilla JS, worker scan unique, worker jobs unique, MCP HTTP local dans le même processus.

## Modules

- `config.py` : bind loopback forcé, `data_dir` absolu.
- `db.py` : migrations versionnées, backup WAL, schéma V2.
- `identity.py` : identité technique, empreinte, affichage redacted.
- `scanner.py` : processus, ports, PPID, classification.
- `discovery.py` : racines disque, scan projets, rapprochement.
- `jobs.py` : file persistante SQLite.
- `ai_docs.py` / `ai_analyze.py` : collecte bornée et analyse LM Studio.
- `permissions.py` / `auth.py` : session humaine, tokens agents.
- `controller.py` : cycle de vie unique.
- `health.py` / `diagnostics.py` / `autorestart.py`
- `api_v1.py` / `mcp_server.py`
- `audit.py`

## Données

Tables : `schema_migrations`, `services` (étendue), `projects`, `endpoints`, `process_observations`, `discovery_roots`, `jobs`, `ai_analyses`, `ai_suggestions`, `operations`, `audit_events`, `api_tokens`, `human_sessions`, `dependencies`, `health_results`, `notifications`.

`host_id` vaut `local`. Pas d’agent distant.

## Sécurité

- Humain : session admin locale + CSRF.
- Agent : Bearer token, scopes, jamais admin.
- Politique agent migrée : restrictive jusqu’à validation.
- Collecte documentaire : `realpath`, racines autorisées, refus des symlinks sortants, taille max, denylist secrets.
- Si un agent a déjà un shell sous le même utilisateur macOS, les tokens ne l’isolent pas. Ils protègent HTTP/MCP.

## Concurrence

Un scan, un worker jobs, plus tard un worker recovery. Au démarrage, jobs `running` et opérations intermédiaires sont repris ou marqués failed.
