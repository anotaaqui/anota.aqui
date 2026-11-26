"""Configuração da resposta automática do WhatsApp."""

from __future__ import annotations

import sqlite3
import time
from typing import Any

MODES = ("heuristic", "llm")
DEFAULT_MODE = "heuristic"


def _now() -> int:
    return int(time.time() * 1000)


def _setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row is not None else default


def _set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (key, value, _now()),
    )


def enabled(conn: sqlite3.Connection) -> bool:
    return _setting(conn, "whatsapp.auto_reply_enabled", "0") == "1"


def mode(conn: sqlite3.Connection) -> str:
    value = _setting(conn, "whatsapp.auto_reply_mode", DEFAULT_MODE)
    return value if value in MODES else DEFAULT_MODE


def set_auto_reply(
    conn: sqlite3.Connection,
    *,
    enabled: bool,
    mode: str,
) -> dict[str, Any]:
    selected = mode if mode in MODES else DEFAULT_MODE
    _set_setting(conn, "whatsapp.auto_reply_enabled", "1" if enabled else "0")
    _set_setting(conn, "whatsapp.auto_reply_mode", selected)
    return snapshot(conn)


def snapshot(conn: sqlite3.Connection) -> dict[str, Any]:
    return {
        "enabled": enabled(conn),
        "mode": mode(conn),
    }
