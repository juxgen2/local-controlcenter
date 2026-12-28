"""Client minimal de l'API locale de LM Studio."""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

DEFAULT_ADDRESS = "127.0.0.1:1234"
_TIMEOUT = 1.5


def normalize_address(value: object) -> str:
    """Normalise une adresse `IP:port` ou une URL http simple."""
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("L’adresse LM Studio est requise")
    if "://" not in raw:
        raw = f"http://{raw}"
    try:
        parsed = urlparse(raw)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Adresse LM Studio invalide") from exc
    if parsed.scheme != "http" or not parsed.hostname:
        raise ValueError("Utilisez une adresse HTTP valide, par exemple 127.0.0.1:1234")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError("L’adresse doit contenir uniquement l’hôte et le port")
    host = parsed.hostname
    if ":" in host:
        host = f"[{host}]"
    return f"{host}:{port or 1234}"


def _get_json(url: str):
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=_TIMEOUT) as response:
        return json.load(response)


def _native_models(payload: dict) -> list[str]:
    """Extrait les modèles chargés via l'API native de LM Studio 0.4+."""
    if not isinstance(payload, dict):
        raise ValueError("Réponse API LM Studio invalide")
    models = payload.get("models", [])
    if not isinstance(models, list):
        raise ValueError("Réponse API LM Studio invalide")
    loaded = []
    for item in models:
        if not isinstance(item, dict):
            continue
        instances = item.get("loaded_instances") or []
        if not instances:
            continue
        instance = instances[0] if isinstance(instances[0], dict) else {}
        name = item.get("display_name") or item.get("key") or instance.get("id")
        if name:
            loaded.append(str(name))
    return loaded


def _compatibility_models(payload: dict) -> list[str]:
    """Extrait les modèles chargés via l'API OpenAI compatible."""
    if not isinstance(payload, dict):
        raise ValueError("Réponse API LM Studio invalide")
    models = payload.get("data", [])
    if not isinstance(models, list):
        raise ValueError("Réponse API LM Studio invalide")
    has_states = any(isinstance(item, dict) and item.get("state") for item in models)
    loaded = [item for item in models if isinstance(item, dict) and (item.get("state") == "loaded" if has_states else True)]
    names = []
    for item in loaded:
        name = item.get("id") or item.get("name")
        if name:
            names.append(str(name))
    return names


def _unavailable(address: str, error: str = "API LLM indisponible. Vérifiez que le serveur LM Studio est actif.") -> dict:
    return {"address": address, "available": False, "model": None, "models": [], "error": error}


def status(address: str = DEFAULT_ADDRESS) -> dict:
    """Renvoie la disponibilité de l'API et les modèles actuellement chargés."""
    try:
        address = normalize_address(address)
    except ValueError as exc:
        return _unavailable(str(address or DEFAULT_ADDRESS), str(exc))
    base_url = f"http://{address}"

    try:
        payload = _get_json(f"{base_url}/api/v1/models")
        models = _native_models(payload)
    except HTTPError as exc:
        if exc.code not in (401, 403, 404, 405):
            return _unavailable(address, f"LM Studio a répondu avec une erreur HTTP {exc.code}")
        # Les versions antérieures n'exposent pas l'API native : fallback OpenAI.
    except (URLError, TimeoutError, OSError, ValueError, TypeError):
        return _unavailable(address)
    else:
        return {"address": address, "available": True, "model": models[0] if models else None, "models": models, "error": None}

    try:
        payload = _get_json(f"{base_url}/v1/models")
        models = _compatibility_models(payload)
    except HTTPError as exc:
        if exc.code == 404:
            return _unavailable(address, "API LLM introuvable. Activez le serveur local dans LM Studio.")
        return _unavailable(address, f"LM Studio a répondu avec une erreur HTTP {exc.code}")
    except (URLError, TimeoutError, OSError, ValueError, TypeError):
        return _unavailable(address)
    return {"address": address, "available": True, "model": models[0] if models else None, "models": models, "error": None}
