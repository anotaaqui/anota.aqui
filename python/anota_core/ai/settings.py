"""Configuração da triagem por LLM."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from ..secrets import protect, unprotect

DEFAULT_PROVIDER = "deepseek"
DEFAULT_MODEL = "deepseek-chat"
DEFAULT_BASE_URL = "https://api.deepseek.com"


class AIError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class AISettings:
    enabled: bool
    provider: str
    model: str
    base_url: str
    configured: bool
    hint: str | None
    last_error: str | None
    last_run_at: int | None


def get(conn: sqlite3.Connection) -> AISettings:
    row = conn.execute("SELECT * FROM ai_settings WHERE id = 1").fetchone()
    if row is None:
        raise AIError("configuração de IA ausente")
    return AISettings(
        enabled=bool(row["enabled"]),
        provider=row["provider"],
        model=row["model"],
        base_url=row["base_url"],
        configured=bool(row["api_key_ciphertext"]),
        hint=row["api_key_hint"],
        last_error=row["last_error"],
        last_run_at=row["last_run_at"],
    )


def ready(conn: sqlite3.Connection) -> bool:
    try:
        settings = get(conn)
    except AIError:
        return False
    return settings.enabled and settings.configured


def get_key(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT api_key_ciphertext FROM ai_settings WHERE id = 1"
    ).fetchone()
    if row is None or not row["api_key_ciphertext"]:
        raise AIError("informe a chave do DeepSeek")
    return unprotect(row["api_key_ciphertext"])


def update(
    conn: sqlite3.Connection,
    *,
    enabled: bool,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
) -> AISettings:
    current = get(conn)
    model = (model if model is not None else current.model).strip() or DEFAULT_MODEL
    base = (base_url if base_url is not None else current.base_url).strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise AIError("base URL inválida")
    token = api_key.strip() if api_key is not None else ""
    ciphertext = None
    hint = current.hint
    if token:
        ciphertext = protect(token)
        hint = token[-4:]

    configured = bool(ciphertext) or current.configured
    if enabled and not configured:
        raise AIError("informe a chave do DeepSeek antes de ativar")

    now = _now()
    if ciphertext:
        conn.execute(
            """UPDATE ai_settings
               SET enabled = ?, provider = ?, model = ?, base_url = ?,
                   api_key_ciphertext = ?, api_key_hint = ?, updated_at = ?
               WHERE id = 1""",
            (1 if enabled else 0, DEFAULT_PROVIDER, model, base, ciphertext, hint, now),
        )
    else:
        conn.execute(
            """UPDATE ai_settings
               SET enabled = ?, provider = ?, model = ?, base_url = ?, updated_at = ?
               WHERE id = 1""",
            (1 if enabled else 0, DEFAULT_PROVIDER, model, base, now),
        )

    if enabled:
        conn.execute(
            """UPDATE whatsapp_messages SET llm_status = 'pending'
               WHERE llm_status = 'none'"""
        )
    return get(conn)


def snapshot(conn: sqlite3.Connection) -> dict[str, Any]:
    settings = get(conn)
    return {
        "enabled": settings.enabled,
        "provider": settings.provider,
        "model": settings.model,
        "base_url": settings.base_url,
        "configured": settings.configured,
        "hint": settings.hint,
        "last_error": settings.last_error,
        "last_run_at": settings.last_run_at,
    }


def clear_key(conn: sqlite3.Connection) -> AISettings:
    conn.execute(
        """UPDATE ai_settings
           SET api_key_ciphertext = NULL, api_key_hint = NULL, enabled = 0,
               last_error = NULL, updated_at = ?
           WHERE id = 1""",
        (_now(),),
    )
    return get(conn)


def _now() -> int:
    import time

    return int(time.time() * 1000)
