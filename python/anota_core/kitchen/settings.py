"""Tempo de tolerância da cozinha."""

from __future__ import annotations

import sqlite3
import time
from typing import Any

DEFAULT_TOLERANCE_MINUTES = 25
DEFAULT_DELIVERY_TOLERANCE_MINUTES = 30
MIN_TOLERANCE_MINUTES = 5
MAX_TOLERANCE_MINUTES = 120
MAX_DELIVERY_TOLERANCE_MINUTES = 240


def _now() -> int:
    return int(time.time() * 1000)


def get_tolerance_minutes(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'kitchen.tolerance_minutes'"
    ).fetchone()
    if row is None:
        return DEFAULT_TOLERANCE_MINUTES
    try:
        value = int(str(row["value"]))
    except (TypeError, ValueError):
        return DEFAULT_TOLERANCE_MINUTES
    return max(MIN_TOLERANCE_MINUTES, min(value, MAX_TOLERANCE_MINUTES))


def set_tolerance_minutes(conn: sqlite3.Connection, minutes: int) -> int:
    value = max(MIN_TOLERANCE_MINUTES, min(int(minutes), MAX_TOLERANCE_MINUTES))
    conn.execute(
        """INSERT INTO settings (key, value, updated_at)
           VALUES ('kitchen.tolerance_minutes', ?, ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (str(value), _now()),
    )
    return value


def get_delivery_tolerance_minutes(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'delivery.tolerance_minutes'"
    ).fetchone()
    if row is None:
        return DEFAULT_DELIVERY_TOLERANCE_MINUTES
    try:
        value = int(str(row["value"]))
    except (TypeError, ValueError):
        return DEFAULT_DELIVERY_TOLERANCE_MINUTES
    return max(MIN_TOLERANCE_MINUTES, min(value, MAX_DELIVERY_TOLERANCE_MINUTES))


def set_delivery_tolerance_minutes(conn: sqlite3.Connection, minutes: int) -> int:
    value = max(
        MIN_TOLERANCE_MINUTES, min(int(minutes), MAX_DELIVERY_TOLERANCE_MINUTES)
    )
    conn.execute(
        """INSERT INTO settings (key, value, updated_at)
           VALUES ('delivery.tolerance_minutes', ?, ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (str(value), _now()),
    )
    return value


def snapshot(conn: sqlite3.Connection) -> dict[str, Any]:
    return {
        "tolerance_minutes": get_tolerance_minutes(conn),
        "delivery_tolerance_minutes": get_delivery_tolerance_minutes(conn),
    }
