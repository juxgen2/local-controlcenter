# MCP Studio Control

Endpoint local : `POST http://127.0.0.1:8765/mcp`

Authentification : `Authorization: Bearer <token>`.

Méthodes : `initialize`, `tools/list`, `tools/call`.

Outils de lecture : `list_projects`, `list_services`, `get_service`, `get_service_status`, `get_service_health`, `list_ports`, `get_system_resources`, `list_llm_models`, `diagnose_service`.

Outils d’action : `start_service`, `stop_service`, `restart_service`, `scan_services`.

Interdit : shell, PID arbitraire, modification de permissions, création de tokens.

Un nom ambigu est refusé. Utiliser `service_id`.
