"""Central de notificações do operador (Pix recebido, avisos do sistema)."""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from .ids import uuid7


def _now() -> int:
    return int(time.time() * 1000)


def add(
    conn: sqlite3.Connection,
    *,
    kind: str,
    ref: str | None,
    title: str,
    body: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if ref is not None:
        existing = conn.execute(
            "SELECT 1 FROM notifications WHERE kind = ? AND ref = ?", (kind, ref)
        ).fetchone()
        if existing is not None:
            return None

    now = _now()
    notification_id = uuid7(now)
    cursor = conn.execute(
        """INSERT OR IGNORE INTO notifications
           (id, kind, ref, title, body, payload_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            notification_id,
            kind,
            ref,
            title,
            body,
            json.dumps(payload, ensure_ascii=False) if payload else None,
            now,
        ),
    )
    if cursor.rowcount != 1:
        return None
    return get(conn, notification_id)


def get(conn: sqlite3.Connection, notification_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM notifications WHERE id = ?", (notification_id,)).fetchone()
    return _row(row)


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    item = dict(row)
    item["payload"] = json.loads(item.pop("payload_json") or "null")
    return item


def list_recent(conn: sqlite3.Connection, *, since: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 100))
    if since is None:
        rows = conn.execute(
            "SELECT * FROM notifications ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM notifications WHERE created_at > ? ORDER BY created_at DESC LIMIT ?",
            (since, limit),
        ).fetchall()
    return [item for item in (_row(row) for row in rows) if item]


def unread_count(conn: sqlite3.Connection) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS n FROM notifications WHERE read_at IS NULL"
    ).fetchone()["n"]


def mark_all_read(conn: sqlite3.Connection) -> int:
    cursor = conn.execute(
        "UPDATE notifications SET read_at = ? WHERE read_at IS NULL", (_now(),)
    )
    return cursor.rowcount


def mark_read(conn: sqlite3.Connection, notification_id: str) -> None:
    conn.execute(
        "UPDATE notifications SET read_at = ? WHERE id = ? AND read_at IS NULL",
        (_now(), notification_id),
    )


def remove(conn: sqlite3.Connection, notification_id: str) -> bool:
    cursor = conn.execute("DELETE FROM notifications WHERE id = ?", (notification_id,))
    return cursor.rowcount > 0


def clear(conn: sqlite3.Connection, *, only_read: bool = False) -> int:
    if only_read:
        cursor = conn.execute("DELETE FROM notifications WHERE read_at IS NOT NULL")
    else:
        cursor = conn.execute("DELETE FROM notifications")
    return cursor.rowcount
