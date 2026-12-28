# API Studio Control V2

L’API historique V1 reste disponible (`/api/state`, `/api/services`, `/api/scan`, Docker, LM Studio).

L’API versionnée `/api/v1` exige un token agent `Authorization: Bearer …` pour les écritures. Les lectures V1 UI restent locales.

Routes principales :

- `GET /api/v1/projects`
- `GET /api/v1/services`
- `GET /api/v1/services/{id}`
- `POST /api/v1/services/{id}/start|stop|restart`
- `GET /api/v1/services/{id}/diagnose`
- `GET /api/v1/system/resources`
- `GET /api/v1/system/ports`
- `GET /api/v1/llm/status`
- `POST /api/v1/llm/models/load|unload`

Les erreurs V1 restent `{ "error": "..." }`. MCP utilise JSON-RPC.
