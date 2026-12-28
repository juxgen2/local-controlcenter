"""Serveur MCP HTTP minimal, localhost, branché sur le même moteur."""

from __future__ import annotations

from typing import Any, Callable

TOOLS = [
    {"name": "list_projects", "description": "Liste les projets connus", "write": False},
    {"name": "list_services", "description": "Liste les services connus", "write": False},
    {"name": "get_service", "description": "Détail d'un service par identifiant stable ou numérique", "write": False},
    {"name": "get_service_status", "description": "Statut d'exécution d'un service", "write": False},
    {"name": "get_service_health", "description": "Santé d'un service", "write": False},
    {"name": "list_ports", "description": "Liste les ports en écoute", "write": False},
    {"name": "get_system_resources", "description": "CPU et mémoire", "write": False},
    {"name": "list_llm_models", "description": "Modèles LM Studio chargés", "write": False},
    {"name": "start_service", "description": "Démarre un service autorisé", "write": True},
    {"name": "stop_service", "description": "Arrête un service autorisé", "write": True},
    {"name": "restart_service", "description": "Redémarre un service autorisé", "write": True},
    {"name": "diagnose_service", "description": "Diagnostic déterministe", "write": False},
    {"name": "scan_services", "description": "Relance le scan", "write": True},
]


def list_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": t["name"],
            "description": t["description"],
            "inputSchema": {"type": "object", "properties": {"service_id": {"type": "integer"}, "query": {"type": "string"}}},
        }
        for t in TOOLS
    ]


def resolve_service(services: list[dict], service_id: int | None = None, query: str | None = None) -> dict:
    if service_id is not None:
        match = next((s for s in services if s["id"] == int(service_id)), None)
        if not match:
            raise ValueError("service introuvable")
        return match
    if query:
        hits = [s for s in services if query.lower() in f"{s.get('name')} {s.get('description')} {s.get('project_name')}".lower()]
        if len(hits) != 1:
            raise ValueError("nom ambigu ou introuvable : utilisez un identifiant stable")
        return hits[0]
    raise ValueError("service_id requis")
