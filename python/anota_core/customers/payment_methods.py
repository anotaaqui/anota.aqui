"""Formas de pagamento conhecidas por cliente.

O mesmo cliente pode ter Pix, dinheiro, cartão etc. Cada forma é adicionada ao
perfil quando aparece, sem excluir as anteriores. Os dados do pagador do Pix
(quando existirem) permitem reconhecer o cliente no futuro.
"""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from ..ids import uuid7

METHODS = ("pix_static", "cash", "card", "stripe")


def _now() -> int:
    return int(time.time() * 1000)


def _digits(value: Any) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _field(item: Any, name: str) -> Any:
    if isinstance(item, dict):
        return item.get(name)
    if hasattr(item, name):
        return getattr(item, name)
    try:
        return item[name]
    except (KeyError, IndexError, TypeError):
        return None


def payer_fields(item: Any) -> dict[str, Any]:
    return {
        "payer_name": str(_field(item, "payer_name") or "").strip() or None,
        "payer_document": _digits(_field(item, "payer_document")) or None,
        "payer_document_type": str(_field(item, "payer_document_type") or "").strip() or None,
        "payer_email": str(_field(item, "payer_email") or "").strip().lower() or None,
        "payer_phone": _digits(_field(item, "payer_phone")) or None,
        "payer_id": str(_field(item, "payer_id") or "").strip() or None,
    }


def payer_keys(item: Any) -> list[str]:
    fields = payer_fields(item)
    keys: list[str] = []
    if fields["payer_id"]:
        keys.append(f"id:{fields['payer_id']}")
    if fields["payer_document"]:
        keys.append(f"doc:{fields['payer_document']}")
    if fields["payer_email"]:
        keys.append(f"email:{fields['payer_email']}")
    if fields["payer_phone"]:
        keys.append(f"phone:{fields['payer_phone']}")
    return keys


def remember(
    conn: sqlite3.Connection,
    customer_id: str,
    method: str,
    *,
    provider: str = "",
    payer_name: str | None = None,
    payer_document: str | None = None,
    payer_document_type: str | None = None,
    payer_email: str | None = None,
    payer_phone: str | None = None,
    payer_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    if method not in METHODS:
        raise ValueError(f"forma de pagamento inválida: {method}")
    now = _now()
    fields = {
        "payer_name": (payer_name or "").strip() or None,
        "payer_document": _digits(payer_document) or None,
        "payer_document_type": (payer_document_type or "").strip() or None,
        "payer_email": (payer_email or "").strip().lower() or None,
        "payer_phone": _digits(payer_phone) or None,
        "payer_id": (payer_id or "").strip() or None,
    }
    keys = [""]
    if fields["payer_id"]:
        keys.append(f"id:{fields['payer_id']}")
    if fields["payer_document"]:
        keys.append(f"doc:{fields['payer_document']}")
    if fields["payer_email"]:
        keys.append(f"email:{fields['payer_email']}")
    if fields["payer_phone"]:
        keys.append(f"phone:{fields['payer_phone']}")

    payload = json.dumps(metadata, ensure_ascii=False) if metadata else None
    for payer_key in dict.fromkeys(keys):
        conn.execute(
            """INSERT INTO customer_payment_methods
                 (id, customer_id, method, provider, payer_key, payer_name,
                  payer_document, payer_document_type, payer_email, payer_phone,
                  payer_id, first_seen_at, last_seen_at, times_used, metadata_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
               ON CONFLICT(customer_id, method, provider, payer_key) DO UPDATE SET
                 last_seen_at = excluded.last_seen_at,
                 times_used = customer_payment_methods.times_used + 1,
                 payer_name = COALESCE(excluded.payer_name, customer_payment_methods.payer_name),
                 payer_document = COALESCE(excluded.payer_document, customer_payment_methods.payer_document),
                 payer_document_type = COALESCE(excluded.payer_document_type, customer_payment_methods.payer_document_type),
                 payer_email = COALESCE(excluded.payer_email, customer_payment_methods.payer_email),
                 payer_phone = COALESCE(excluded.payer_phone, customer_payment_methods.payer_phone),
                 payer_id = COALESCE(excluded.payer_id, customer_payment_methods.payer_id),
                 metadata_json = COALESCE(excluded.metadata_json, customer_payment_methods.metadata_json)""",
            (
                uuid7(now),
                customer_id,
                method,
                provider or "",
                payer_key,
                fields["payer_name"],
                fields["payer_document"],
                fields["payer_document_type"],
                fields["payer_email"],
                fields["payer_phone"],
                fields["payer_id"],
                now,
                now,
                payload,
            ),
        )


def remember_order(
    conn: sqlite3.Connection,
    order_id: str,
    method: str,
    *,
    provider: str = "",
    item: Any = None,
) -> None:
    row = conn.execute(
        "SELECT customer_id FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if row is None:
        return
    fields = payer_fields(item) if item is not None else {}
    remember(
        conn,
        row["customer_id"],
        method,
        provider=provider,
        **fields,
    )


def methods_for_customer(
    conn: sqlite3.Connection, customer_id: str
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT method, MAX(last_seen_at) AS last_seen_at,
                  SUM(times_used) AS times_used
           FROM customer_payment_methods
           WHERE customer_id = ?
           GROUP BY method
           ORDER BY last_seen_at DESC""",
        (customer_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def find_customer_by_payer(conn: sqlite3.Connection, item: Any) -> str | None:
    keys = payer_keys(item)
    if not keys:
        return None
    placeholders = ",".join("?" for _ in keys)
    rows = conn.execute(
        f"""SELECT DISTINCT customer_id
            FROM customer_payment_methods
            WHERE method = 'pix_static' AND payer_key IN ({placeholders})""",
        keys,
    ).fetchall()
    customers = {row["customer_id"] for row in rows}
    if len(customers) == 1:
        return next(iter(customers))
    return None
