from studio_control.redact import redact


def test_masks_password_and_token():
    out = redact("connect --password=hunter2 --token=abc123")
    assert "hunter2" not in out and "abc123" not in out
    assert "********" in out


def test_masks_api_key_and_bearer():
    out = redact("Authorization: Bearer secret-token-xyz")
    assert "secret-token-xyz" not in out
    assert "api_key=********" in redact("api_key=sk-123456")


def test_masks_env_secrets():
    out = redact("export AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI")
    assert "wJalrXUtnFEMI" not in out


def test_keeps_normal_text():
    assert redact("python -m http.server 8000") == "python -m http.server 8000"