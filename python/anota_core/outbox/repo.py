"""Caixa de saída por tema."""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from ..db import transaction
from ..ids import uuid7

COMPOSABLE = ("queued", "blocked")
ALLOWED: dict[str, tuple[str, ...]] = {
    "queued": ("inserting", "inserted", "blocked", "canceled", "expired"),
    "inserting": ("inserted", "blocked", "queued", "canceled"),
    "inserted": ("sent", "queued", "canceled", "expired"),
    "sent": (),
    "blocked": ("queued", "inserting", "inserted", "canceled", "expired"),
    "canceled": (),
    "expired": (),
}


class OutboxError(RuntimeError):
    def __init__(self, code: str, message: str | None = None) -> None:
        super().__init__(message or code)
        self.code = code


def _now() -> int:
    return int(time.time() * 1000)


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


_SELECT = """
  SELECT i.*, t.slug AS theme
  FROM outbox_items i
  JOIN themes t ON t.id = i.theme_id
"""


def get_item(conn: sqlite3.Connection, item_id: str) -> dict[str, Any] | None:
    return _row(conn.execute(f"{_SELECT} WHERE i.id = ?", (item_id,)).fetchone())


def ensure_customer(
    conn: sqlite3.Connection, phone_e164: str, name: str | None = None
) -> dict[str, Any]:
    digits = "".join(ch for ch in phone_e164 if ch.isdigit())
    if len(digits) < 10:
        raise OutboxError("invalid_phone", "telefone inválido")
    now = _now()
    row = conn.execute(
        """
        INSERT INTO customers (id, name, phone_e164, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(phone_e164) DO UPDATE SET
          name = COALESCE(excluded.name, customers.name),
          updated_at = excluded.updated_at
        RETURNING id, phone_e164, name
        """,
        (uuid7(now), name, digits, now, now),
    ).fetchone()
    if row is None:
        raise OutboxError("customer_failed")
    return dict(row)


def enqueue(
    conn: sqlite3.Connection,
    *,
    theme: str,
    customer_id: str,
    body: str,
    order_id: str | None = None,
    template_id: str | None = None,
    event_key: str | None = None,
    priority: int = 50,
    run_id: str | None = None,
    actor: str = "agent",
) -> dict[str, Any]:
    text = (body or "").strip()
    if not text:
        raise OutboxError("empty_body")
    if len(text) > 4000:
        raise OutboxError("body_too_long")

    theme_row = conn.execute(
        "SELECT id FROM themes WHERE slug = ? AND active = 1", (theme,)
    ).fetchone()
    if theme_row is None:
        raise OutboxError("unknown_theme", f"tema desconhecido: {theme}")
    if conn.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone() is None:
        raise OutboxError("unknown_customer")

    now = _now()
    item_id = uuid7(now)
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO outbox_items
              (id, theme_id, customer_id, order_id, template_id, event_key, body, status, priority, run_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?)
            """,
            (item_id, theme_row["id"], customer_id, order_id, template_id, event_key, text, priority, run_id, now, now),
        )
        conn.execute(
            """
            INSERT INTO outbox_events (id, item_id, from_status, to_status, actor, run_id, ts)
            VALUES (?, ?, NULL, 'queued', ?, ?, ?)
            """,
            (uuid7(now), item_id, actor, run_id, now),
        )
    item = get_item(conn, item_id)
    if item is None:
        raise OutboxError("enqueue_failed")
    return item


def list_unanswered(conn: sqlite3.Connection, theme: str | None = None) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""{_SELECT}
        WHERE i.status IN ('queued', 'blocked')
          AND (? IS NULL OR t.slug = ?)
        ORDER BY i.priority ASC, i.created_at ASC""",
        (theme, theme),
    ).fetchall()
    return [dict(row) for row in rows]


def list_by_status(
    conn: sqlite3.Connection, status: str, theme: str | None = None
) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""{_SELECT}
        WHERE i.status = ?
          AND (? IS NULL OR t.slug = ?)
        ORDER BY i.priority ASC, i.created_at ASC""",
        (status, theme, theme),
    ).fetchall()
    return [dict(row) for row in rows]


def _update(
    conn: sqlite3.Connection,
    item_id: str,
    target: str,
    *,
    actor: str,
    actor_ref: str | None = None,
    run_id: str | None = None,
    meta: dict[str, Any] | None = None,
    **patch: Any,
) -> dict[str, Any]:
    with transaction(conn):
        item = get_item(conn, item_id)
        if item is None:
            raise OutboxError("item_not_found")
        if target not in ALLOWED[item["status"]]:
            raise OutboxError("invalid_transition", f"{item['status']} -> {target}")

        now = _now()
        sets = ["status = ?", "updated_at = ?"]
        params: list[Any] = [target, now]
        for column in ("inserted_at", "sent_at", "sent_evidence", "blocked_reason", "expires_at", "attempts", "body"):
            if column in patch:
                sets.append(f"{column} = ?")
                params.append(patch[column])
        params.extend([item_id, item["status"]])

        cursor = conn.execute(
            f"UPDATE outbox_items SET {', '.join(sets)} WHERE id = ? AND status = ?", params
        )
        if cursor.rowcount != 1:
            raise OutboxError("conflict")

        conn.execute(
            """INSERT INTO outbox_events
               (id, item_id, from_status, to_status, actor, actor_ref, run_id, ts, meta_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                uuid7(now),
                item_id,
                item["status"],
                target,
                actor,
                actor_ref,
                run_id,
                now,
                json.dumps(meta, ensure_ascii=False) if meta else None,
            ),
        )
    updated = get_item(conn, item_id)
    if updated is None:
        raise OutboxError("item_not_found")
    return updated


def mark_inserting(conn: sqlite3.Connection, item_id: str, *, actor: str = "human") -> dict[str, Any]:
    return _update(conn, item_id, "inserting", actor=actor, attempts=1)


def mark_inserted(conn: sqlite3.Connection, item_id: str, *, actor: str = "human") -> dict[str, Any]:
    return _update(conn, item_id, "inserted", actor=actor, inserted_at=_now())


def mark_blocked(
    conn: sqlite3.Connection, item_id: str, reason: str, *, actor: str = "human"
) -> dict[str, Any]:
    return _update(conn, item_id, "blocked", actor=actor, blocked_reason=reason, meta={"reason": reason})


def mark_sent(
    conn: sqlite3.Connection, item_id: str, evidence: str = "manual", *, actor: str = "human"
) -> dict[str, Any]:
    return _update(conn, item_id, "sent", actor=actor, sent_at=_now(), sent_evidence=evidence)


def requeue(conn: sqlite3.Connection, item_id: str, *, actor: str = "human") -> dict[str, Any]:
    return _update(conn, item_id, "queued", actor=actor, blocked_reason=None)


def cancel_item(
    conn: sqlite3.Connection, item_id: str, reason: str, *, actor: str = "human"
) -> dict[str, Any]:
    return _update(conn, item_id, "canceled", actor=actor, meta={"reason": reason})


def edit_body(
    conn: sqlite3.Connection, item_id: str, body: str, *, actor: str = "agent"
) -> dict[str, Any]:
    text = (body or "").strip()
    if not text or len(text) > 4000:
        raise OutboxError("invalid_body")
    item = get_item(conn, item_id)
    if item is None:
        raise OutboxError("item_not_found")
    if item["status"] not in COMPOSABLE:
        raise OutboxError("invalid_state", f"não é possível editar em {item['status']}")
    return _update(conn, item_id, item["status"], actor=actor, body=text, meta={"edited": True})
