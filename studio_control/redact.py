"""Masquage des secrets dans les commandes et les logs affichés."""

from __future__ import annotations

import re

_MASK = "********"

# clé=valeur / clé: valeur pour les noms sensibles
_KEY_VALUE_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|"
    r"secret[_-]?key|auth[_-]?token|client[_-]?secret|credentials?)\b"
    r"(\s*[:=]\s*|\s+)(\"[^\"]*\"|'[^']*'|\S+)"
)
# drapeaux CLI --password=... / --password ...
_FLAG_RE = re.compile(r"(?i)(--?(?:password|passwd|token|secret|api[_-]?key|access[_-]?key|auth))\b(\s*=\s*|\s+)(\"[^\"]*\"|'[^']*'|\S+)")
_BEARER_RE = re.compile(r"(?i)\b(Bearer|Basic)\s+\S+")
# variables d'environnement connues sensibles
_ENV_RE = re.compile(
    r"(?im)^([ \t]*(?:export\s+)?(?:AWS_SECRET_ACCESS_KEY|DATABASE_URL|POSTGRES_PASSWORD|"
    r"MYSQL_PASSWORD|REDIS_PASSWORD|GITHUB_TOKEN|OPENAI_API_KEY|ANTHROPIC_API_KEY)\s*=\s*).+$"
)


def redact(text: str | None) -> str:
    """Masque les valeurs sensibles. Ligne par ligne pour préserver la structure."""
    if not text:
        return ""
    out: list[str] = []
    for line in text.splitlines():
        line = _ENV_RE.sub(r"\1" + _MASK, line)
        line = _BEARER_RE.sub(r"\1 " + _MASK, line)
        line = _FLAG_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{_MASK}", line)
        line = _KEY_VALUE_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{_MASK}", line)
        out.append(line)
    return "\n".join(out)