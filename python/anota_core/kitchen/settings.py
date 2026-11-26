"""Tempo de tolerância da cozinha."""

from __future__ import annotations

import sqlite3
import time
from typing import Any

DEFAULT_TOLERANCE_MINUTES = 25
DEFAULT_DELIVERY_TOLERANCE_MINUTES = 30
DEFAULT_DELIVERY_ESTIMATE_MINUTES = 50
MIN_TOLERANCE_MINUTES = 5
MAX_TOLERANCE_MINUTES = 120
MAX_DELIVERY_TOLERANCE_MINUTES = 240
MAX_DELIVERY_ESTIMATE_MINUTES = 180
DEFAULT_REQUEST_REFERENCE = True
DEFAULT_REQUEST_ACCESS = True
DEFAULT_DELIVERY_FEE_CENTS = 500
MIN_DELIVERY_FEE_CENTS = 0
MAX_DELIVERY_FEE_CENTS = 5000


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


def get_delivery_estimate_minutes(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'delivery.estimate_minutes'"
    ).fetchone()
    if row is None:
        return DEFAULT_DELIVERY_ESTIMATE_MINUTES
    try:
        value = int(str(row["value"]))
    except (TypeError, ValueError):
        return DEFAULT_DELIVERY_ESTIMATE_MINUTES
    return max(10, min(value, MAX_DELIVERY_ESTIMATE_MINUTES))


def set_delivery_estimate_minutes(conn: sqlite3.Connection, minutes: int) -> int:
    value = max(10, min(int(minutes), MAX_DELIVERY_ESTIMATE_MINUTES))
    conn.execute(
        """INSERT INTO settings (key, value, updated_at)
           VALUES ('delivery.estimate_minutes', ?, ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (str(value), _now()),
    )
    return value


def _bool_setting(conn: sqlite3.Connection, key: str, default: bool) -> bool:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return default
    return str(row["value"]) != "0"


def _set_bool(conn: sqlite3.Connection, key: str, enabled: bool) -> bool:
    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (key, "1" if enabled else "0", _now()),
    )
    return enabled


def get_request_reference(conn: sqlite3.Connection) -> bool:
    return _bool_setting(conn, "delivery.request_reference", DEFAULT_REQUEST_REFERENCE)


def set_request_reference(conn: sqlite3.Connection, enabled: bool) -> bool:
    return _set_bool(conn, "delivery.request_reference", enabled)


def get_request_access(conn: sqlite3.Connection) -> bool:
    return _bool_setting(conn, "delivery.request_access", DEFAULT_REQUEST_ACCESS)


def set_request_access(conn: sqlite3.Connection, enabled: bool) -> bool:
    return _set_bool(conn, "delivery.request_access", enabled)


def get_delivery_fee_cents(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'delivery.fee_cents'"
    ).fetchone()
    if row is None:
        return DEFAULT_DELIVERY_FEE_CENTS
    try:
        value = int(str(row["value"]))
    except (TypeError, ValueError):
        return DEFAULT_DELIVERY_FEE_CENTS
    return max(MIN_DELIVERY_FEE_CENTS, min(value, MAX_DELIVERY_FEE_CENTS))


def set_delivery_fee_cents(conn: sqlite3.Connection, cents: int) -> int:
    value = max(
        MIN_DELIVERY_FEE_CENTS, min(int(cents), MAX_DELIVERY_FEE_CENTS)
    )
    conn.execute(
        """INSERT INTO settings (key, value, updated_at)
           VALUES ('delivery.fee_cents', ?, ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (str(value), _now()),
    )
    return value


def snapshot(conn: sqlite3.Connection) -> dict[str, Any]:
    return {
        "tolerance_minutes": get_tolerance_minutes(conn),
        "delivery_tolerance_minutes": get_delivery_tolerance_minutes(conn),
        "delivery_estimate_minutes": get_delivery_estimate_minutes(conn),
        "delivery_fee_cents": get_delivery_fee_cents(conn),
        "request_reference": get_request_reference(conn),
        "request_access": get_request_access(conn),
    }
