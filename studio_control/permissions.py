"""Moteur de permissions unique pour UI, API et MCP."""

from __future__ import annotations

from typing import Any

READ_ACTIONS = {"view", "view_logs", "diagnose", "status", "health"}
WRITE_ACTIONS = {"start", "stop", "restart", "load_model", "unload_model", "auto_restart"}
ADMIN_ACTIONS = {"manage_tokens", "manage_permissions", "manage_settings", "validate"}


class PermissionDenied(Exception):
    def __init__(self, message: str, status: int = 403):
        super().__init__(message)
        self.status = status


def authorize(actor: dict[str, Any], action: str, service: dict[str, Any] | None = None) -> None:
    kind = actor.get("kind") or "anonymous"
    if kind == "human":
        if action in ADMIN_ACTIONS or action in READ_ACTIONS or action in WRITE_ACTIONS or action == "scan":
            return
        raise PermissionDenied("action inconnue")
    if kind != "agent":
        if action in READ_ACTIONS:
            return
        raise PermissionDenied("authentification requise")
    scopes = set(actor.get("scopes") or [])
    if "admin" in scopes:
        raise PermissionDenied("un token agent ne peut pas être administrateur")
    if action in ADMIN_ACTIONS:
        raise PermissionDenied("action réservée à l'humain")
    if action in READ_ACTIONS and ("read" in scopes or "write" in scopes):
        if service and service.get("management_level") == "system" and action == "view_logs":
            return
        return
    if action not in WRITE_ACTIONS and action != "scan":
        raise PermissionDenied("permission insuffisante")
    if "write" not in scopes:
        raise PermissionDenied("token en lecture seule")
    if not service:
        if action == "scan" and "write" in scopes:
            return
        raise PermissionDenied("service requis")
    level = service.get("management_level") or "read_only"
    policy = service.get("agent_policy") or "deny"
    if level in {"system", "read_only"} or policy != "allow":
        raise PermissionDenied("service non autorisé pour les agents")
    if level == "protected" and action in {"stop", "restart", "unload_model"}:
        raise PermissionDenied("service protégé : confirmation humaine requise")
    if action in {"start", "restart"} and not service.get("start_command_validated"):
        raise PermissionDenied("commande de démarrage non validée")
