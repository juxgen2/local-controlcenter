# Progression V2

Point de restauration V1 : `ae29654` sur `main`.
Branche de travail : `v2`.

## État

- Baseline Git V1 : fait
- Documentation de suivi : fait
- V2.1 Smart Inventory : fait (projets, identité, scan disque, IA, UI Projects/Services)
- V2.2 Secure Control : fait (permissions, lifecycle, audit, validation agent deny par défaut)
- V2.3 Agent Ready : fait (tokens, `/api/v1`, MCP `/mcp`, docs Hermes)
- V2.4 Health & Recovery : fait (health, diagnostic, auto-restart off par défaut)
- V2.5 AI Infrastructure : fait (inventaire, load/unload API officielle)
- V2.6 Finalisation : fait (docs, UI, 53+ tests)

## Tests

`uv run python -m pytest -q` → 53 passed au dernier run.

## Reprise

Si interruption : relancer les tests, vérifier l’UI sur un port libre, terminer README/docs, commit.

## Limites connues

- L’UI locale historique reste utilisable sans session, pour ne pas casser V1. Les agents passent par token.
- MCP est un endpoint JSON-RPC local compatible Hermes HTTP, pas un second processus.
- Load/unload LM Studio dépend de l’API réellement installée et d’un éventuel token LM Studio.
- L’auto-restart ne se déclenche que si explicitement activé sur un service validé.
- Un agent disposant déjà d’un shell sous le même utilisateur macOS n’est pas isolé par les tokens.
