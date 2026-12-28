"""Client de l'API locale de LM Studio."""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

DEFAULT_ADDRESS = "127.0.0.1:1234"
_TIMEOUT = 1.5
_CHAT_TIMEOUT = 60
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def normalize_address(value: object) -> str:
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
    if host not in LOOPBACK:
        raise ValueError("LM Studio doit être joint uniquement en localhost")
    if ":" in host:
        host = f"[{host}]"
    return f"{host}:{port or 1234}"


def _headers(token: str | None = None) -> dict[str, str]:
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _get_json(url: str, timeout: float = _TIMEOUT, token: str | None = None):
    request = Request(url, headers=_headers(token))
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _post_json(url: str, payload: dict, timeout: float = _CHAT_TIMEOUT, token: str | None = None):
    data = json.dumps(payload).encode()
    request = Request(url, data=data, headers=_headers(token), method="POST")
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _native_models(payload: dict) -> list[str]:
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
    return {"address": address, "available": False, "model": None, "models": [], "inventory": [], "error": error}


def status(address: str = DEFAULT_ADDRESS, token: str | None = None) -> dict:
    try:
        address = normalize_address(address)
    except ValueError as exc:
        return _unavailable(str(address or DEFAULT_ADDRESS), str(exc))
    base_url = f"http://{address}"

    try:
        payload = _get_json(f"{base_url}/api/v1/models")
        models = _native_models(payload)
        inventory = payload.get("models") if isinstance(payload, dict) else []
    except HTTPError as exc:
        if exc.code not in (401, 403, 404, 405):
            return _unavailable(address, f"LM Studio a répondu avec une erreur HTTP {exc.code}")
    except (URLError, TimeoutError, OSError, ValueError, TypeError):
        return _unavailable(address)
    else:
        return {
            "address": address, "available": True, "model": models[0] if models else None,
            "models": models, "inventory": inventory if isinstance(inventory, list) else [], "error": None,
        }

    try:
        payload = _get_json(f"{base_url}/v1/models")
        models = _compatibility_models(payload)
    except HTTPError as exc:
        if exc.code == 404:
            return _unavailable(address, "API LLM introuvable. Activez le serveur local dans LM Studio.")
        return _unavailable(address, f"LM Studio a répondu avec une erreur HTTP {exc.code}")
    except (URLError, TimeoutError, OSError, ValueError, TypeError):
        return _unavailable(address)
    return {
        "address": address, "available": True, "model": models[0] if models else None,
        "models": models, "inventory": payload.get("data") if isinstance(payload, dict) else [], "error": None,
    }


def chat_json(address: str, model: str, system: str, user: str, token: str | None = None) -> dict:
    address = normalize_address(address)
    payload = {
        "model": model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    try:
        data = _post_json(f"http://{address}/v1/chat/completions", payload, token=token)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        raise ValueError(f"inférence LM Studio impossible: {exc}") from exc
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("réponse LM Studio inattendue") from exc
    text = str(content).strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.split("\n", 1)[-1]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start:end + 1])
        raise


def load_model(address: str, model: str, token: str | None = None) -> dict:
    address = normalize_address(address)
    return _post_json(f"http://{address}/api/v1/models/load", {"model": model}, timeout=120, token=token)


def unload_model(address: str, instance_id: str, token: str | None = None) -> dict:
    address = normalize_address(address)
    return _post_json(f"http://{address}/api/v1/models/unload", {"instance_id": instance_id}, timeout=60, token=token)
