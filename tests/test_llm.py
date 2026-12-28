import pytest
from urllib.error import HTTPError, URLError

from studio_control import llm


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("127.0.0.1:1234", "127.0.0.1:1234"),
        ("localhost", "localhost:1234"),
        ("http://127.0.0.1:1235/", "127.0.0.1:1235"),
        ("[::1]:1234", "[::1]:1234"),
    ],
)
def test_normalize_address(value, expected):
    assert llm.normalize_address(value) == expected


@pytest.mark.parametrize("value", ["", "https://127.0.0.1:1234", "127.0.0.1:1234/v1"])
def test_normalize_address_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        llm.normalize_address(value)


def test_native_api_returns_loaded_model(monkeypatch):
    def fake_get_json(url):
        assert url == "http://127.0.0.1:1234/api/v1/models"
        return {"models": [
            {"key": "model/unloaded", "loaded_instances": []},
            {"key": "model/loaded", "display_name": "Model Loaded", "loaded_instances": [{"id": "model/loaded"}]},
        ]}

    monkeypatch.setattr(llm, "_get_json", fake_get_json)
    result = llm.status()
    assert result["available"] is True
    assert result["model"] == "Model Loaded"
    assert result["models"] == ["Model Loaded"]


def test_compatibility_api_fallback_ignores_unloaded_models(monkeypatch):
    def fake_get_json(url):
        if url.endswith("/api/v1/models"):
            raise HTTPError(url, 404, "Not Found", hdrs=None, fp=None)
        assert url == "http://127.0.0.1:1234/v1/models"
        return {"data": [
            {"id": "model/unloaded", "state": "not-loaded"},
            {"id": "model/loaded", "state": "loaded"},
        ]}

    monkeypatch.setattr(llm, "_get_json", fake_get_json)
    result = llm.status()
    assert result["available"] is True
    assert result["model"] == "model/loaded"


def test_unreachable_api_returns_unavailable(monkeypatch):
    def fake_get_json(url):
        raise URLError("connection refused")

    monkeypatch.setattr(llm, "_get_json", fake_get_json)
    result = llm.status()
    assert result["available"] is False
    assert result["model"] is None
    assert result["error"]
