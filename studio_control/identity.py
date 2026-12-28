"""Identité technique, empreinte et affichage séparés."""

from __future__ import annotations

import hashlib
import os
import re

from .redact import redact

_INTERPRETERS = ("python", "python3", "node", "java", "ruby")


def normalize_cmdline(cmdline: list[str]) -> str:
    parts = []
    for arg in cmdline:
        if "/" in arg and arg.rsplit("/", 1)[-1] in _INTERPRETERS:
            parts.append(arg.rsplit("/", 1)[-1])
        else:
            parts.append(arg)
    return " ".join(parts)


def technical_identity(cwd: str | None, cmdline: list[str], exe: str | None = None) -> str:
    exe_name = os.path.basename(exe or (cmdline[0] if cmdline else ""))
    return f"{cwd or ''}|{normalize_cmdline(cmdline)}|{exe_name}"


def fingerprint(cwd: str | None, cmdline: list[str], exe: str | None = None) -> str:
    return hashlib.sha256(technical_identity(cwd, cmdline, exe).encode()).hexdigest()


def display_command(cmdline: list[str] | str | None) -> str:
    if not cmdline:
        return ""
    text = cmdline if isinstance(cmdline, str) else " ".join(cmdline)
    return redact(text)


def discovered_key(cwd: str | None, cmdline: list[str]) -> str:
    digest = hashlib.sha1(f"{cwd or ''}|{normalize_cmdline(cmdline)}".encode()).hexdigest()[:16]
    return "native:" + digest


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return slug or "item"


def looks_redacted(command: str | None) -> bool:
    return bool(command) and "********" in command
