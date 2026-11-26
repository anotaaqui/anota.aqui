"""Painel do Mercado Pago: sincronização e estatísticas das transações Pix.

As transações vêm da conta do Mercado Pago e são independentes dos pedidos.
O vínculo com um pedido é opcional (external_reference começa com orders.id).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from datetime import datetime, timedelta
from typing import Any

from ..alerts import add as add_alert
from ..ids import uuid7
from ..money import cents_to_brl
from .mercadopago import MercadoPagoClient, TransactionResult
from .settings import get_mercadopago_token, snapshot

PAGE_SIZE = 50
MAX_PAGES = 20
MAX_DAYS = 90


def _now() -> int:
    return int(time.time() * 1000)


def _parse_date(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d")


def _upsert(conn: sqlite3.Connection, tx: TransactionResult, environment: str) -> None:
    order = None
    reference = (tx.external_reference or "").split(":", 1)[0]
    if reference:
        order = conn.execute(
            "SELECT id FROM orders WHERE id = ?", (reference,)
        ).fetchone()

    payload = f"{tx.provider_payment_id}:{tx.status}:{tx.amount_cents}:{tx.date_created_ms}"
    conn.execute(
        """
        INSERT INTO mp_transactions
          (id, status, status_detail, amount_cents, fee_cents, net_cents, currency,
           description, external_reference, order_id, payer_email, payment_method,
           date_created, date_approved, source, environment, raw_hash, synced_at,
           payer_name, payer_document, payer_document_type, payer_phone, payer_id, payer_bank)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'mercadopago', ?, ?, ?,
                ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          status = excluded.status,
          status_detail = excluded.status_detail,
          amount_cents = excluded.amount_cents,
          fee_cents = excluded.fee_cents,
          net_cents = excluded.net_cents,
          currency = excluded.currency,
          description = excluded.description,
          external_reference = excluded.external_reference,
          order_id = excluded.order_id,
          payer_email = excluded.payer_email,
          payment_method = excluded.payment_method,
          date_created = excluded.date_created,
          date_approved = excluded.date_approved,
          environment = excluded.environment,
          raw_hash = excluded.raw_hash,
          synced_at = excluded.synced_at,
          payer_name = COALESCE(excluded.payer_name, mp_transactions.payer_name),
          payer_document = COALESCE(excluded.payer_document, mp_transactions.payer_document),
          payer_document_type = COALESCE(excluded.payer_document_type, mp_transactions.payer_document_type),
          payer_phone = COALESCE(excluded.payer_phone, mp_transactions.payer_phone),
          payer_id = COALESCE(excluded.payer_id, mp_transactions.payer_id),
          payer_bank = COALESCE(excluded.payer_bank, mp_transactions.payer_bank)
        """,
        (
            tx.provider_payment_id,
            tx.status,
            tx.status_detail,
            tx.amount_cents,
            tx.fee_cents,
            tx.net_cents,
            tx.currency,
            tx.description,
            tx.external_reference,
            order["id"] if order else None,
            tx.payer_email,
            tx.payment_method,
            tx.date_created_ms,
            tx.date_approved_ms,
            environment,
            hashlib.sha256(payload.encode()).hexdigest(),
            _now(),
            tx.payer_name,
            tx.payer_document,
            tx.payer_document_type,
            tx.payer_phone,
            tx.payer_id,
            tx.payer_bank,
        ),
    )


def sync(
    conn: sqlite3.Connection,
    *,
    days: int = 30,
    client: MercadoPagoClient | None = None,
    notify_since: int | None = None,
) -> dict[str, Any]:
    days = max(1, min(days, MAX_DAYS))
    policy = snapshot(conn)
    environment = "test" if policy["mp_sandbox"] else "production"
    token = get_mercadopago_token(conn)
    sdk = client or MercadoPagoClient(token)

    state = conn.execute("SELECT last_sync_at FROM mp_sync_state WHERE id = 1").fetchone()
    last_sync = state["last_sync_at"] if state else None
    now = _now()
    begin = now - days * 86_400_000

    if last_sync is None:
        # primeira sincronização: só notifica o que é novo desde o start/últimos 15 min
        if notify_since is None:
            cutoff = 0
            suppress = True
        else:
            cutoff = max(notify_since, now - 15 * 60_000)
            suppress = False
    else:
        cutoff = max(last_sync - 600_000, now - 6 * 3_600_000)
        suppress = False

    offset = 0
    total = 0
    synced = 0
    notified = 0

    try:
        while True:
            items, total = sdk.search_pix_transactions(begin, now, offset=offset, limit=PAGE_SIZE)
            for item in items:
                previous = conn.execute(
                    "SELECT status FROM mp_transactions WHERE id = ?",
                    (item.provider_payment_id,),
                ).fetchone()
                _upsert(conn, item, environment)
                if item.status == "approved":
                    _refresh_pix_alert(conn, item)
                synced += 1

                became_approved = item.status == "approved" and (
                    previous is None or previous["status"] != "approved"
                )
                if (
                    not suppress
                    and became_approved
                    and item.date_created_ms is not None
                    and item.date_created_ms >= cutoff
                ):
                    if _notify_pix(conn, item) is not None:
                        notified += 1

            offset += len(items)
            if not items or offset >= total or offset >= PAGE_SIZE * MAX_PAGES:
                break
        conn.execute(
            "UPDATE mp_sync_state SET last_sync_at = ?, last_error = NULL WHERE id = 1",
            (_now(),),
        )
    except Exception as error:
        conn.execute(
            "UPDATE mp_sync_state SET last_error = ? WHERE id = 1", (str(error),)
        )
        raise

    return {"synced": synced, "total": total, "notified": notified, "last_sync_at": _now()}


def _format_document(number: str | None) -> str | None:
    digits = "".join(ch for ch in (number or "") if ch.isdigit())
    if len(digits) == 11:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"
    if len(digits) == 14:
        return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"
    return number or None


def _public_email(email: str | None) -> str | None:
    value = (email or "").strip()
    if not value:
        return None
    local = value.split("@", 1)[0]
    if local and set(local.upper()) <= {"X"}:
        return None
    return value


def _payer_label(item: TransactionResult) -> str | None:
    if item.payer_name:
        return item.payer_name
    document = _format_document(item.payer_document)
    if document:
        return f"{item.payer_document_type or 'Documento'} {document}"
    return _public_email(item.payer_email)


def _notify_pix(conn: sqlite3.Connection, item: TransactionResult) -> dict[str, Any] | None:
    body, payload = _pix_message(conn, item)
    return add_alert(
        conn,
        kind="mp_pix",
        ref=item.provider_payment_id,
        title="Pix recebido",
        body=body,
        payload=payload,
    )


def _pix_message(conn: sqlite3.Connection, item: TransactionResult) -> tuple[str, dict[str, Any]]:
    linked = conn.execute(
        """SELECT o.number FROM mp_transactions t
           JOIN orders o ON o.id = t.order_id
           WHERE t.id = ?""",
        (item.provider_payment_id,),
    ).fetchone()
    who = _payer_label(item) or "Pagador não identificado"
    body = f"{cents_to_brl(item.amount_cents)} · {who}"
    body += f" · pedido #{linked['number']}" if linked else " · sem vínculo"
    payload = {
        "transaction_id": item.provider_payment_id,
        "amount_cents": item.amount_cents,
        "order_number": linked["number"] if linked else None,
        "description": item.description,
        "payer_name": item.payer_name,
        "payer_document": _format_document(item.payer_document),
        "payer_document_type": item.payer_document_type,
        "payer_email": _public_email(item.payer_email),
        "payer_phone": item.payer_phone,
        "payer_bank": item.payer_bank,
        "payer_id": item.payer_id,
    }
    return body, payload


def _refresh_pix_alert(conn: sqlite3.Connection, item: TransactionResult) -> None:
    """Atualiza uma notificação existente quando o Mercado Pago enriquece os dados."""
    row = conn.execute(
        "SELECT id, body, payload_json FROM notifications WHERE kind = 'mp_pix' AND ref = ?",
        (item.provider_payment_id,),
    ).fetchone()
    if row is None:
        return
    try:
        current = json.loads(row["payload_json"] or "{}")
    except json.JSONDecodeError:
        current = {}
    body, payload = _pix_message(conn, item)
    if current == payload and row["body"] == body:
        return
    conn.execute(
        "UPDATE notifications SET body = ?, payload_json = ? WHERE id = ?",
        (body, json.dumps(payload, ensure_ascii=False), row["id"]),
    )


def _source(conn: sqlite3.Connection) -> str | None:
    real = conn.execute(
        "SELECT 1 FROM mp_transactions WHERE source = 'mercadopago' LIMIT 1"
    ).fetchone()
    if real:
        return "mercadopago"
    demo = conn.execute("SELECT 1 FROM mp_transactions WHERE source = 'demo' LIMIT 1").fetchone()
    return "demo" if demo else None


def stats(conn: sqlite3.Connection, *, days: int = 30) -> dict[str, Any]:
    days = max(1, min(days, MAX_DAYS))
    policy = snapshot(conn)
    source = _source(conn)
    now = _now()
    begin = now - days * 86_400_000

    state = conn.execute("SELECT last_sync_at, last_error FROM mp_sync_state WHERE id = 1").fetchone()

    if source is None:
        return {
            "configured": policy["mp_configured"],
            "hint": policy["mp_hint"],
            "mode": policy["mode"],
            "source": "empty",
            "demo": False,
            "period_days": days,
            "last_sync_at": state["last_sync_at"] if state else None,
            "last_error": state["last_error"] if state else None,
            "totals": {
                "count": 0,
                "gross_cents": 0,
                "fee_cents": 0,
                "net_cents": 0,
                "average_cents": 0,
                "approved": 0,
                "approval_rate": 0,
            },
            "by_status": {},
            "series": [],
            "transactions": [],
        }

    rows = [
        dict(row)
        for row in conn.execute(
            """SELECT t.*, o.number AS order_number
               FROM mp_transactions t LEFT JOIN orders o ON o.id = t.order_id
               WHERE t.source = ? AND COALESCE(t.date_created, 0) >= ?
               ORDER BY t.date_created DESC""",
            (source, begin),
        )
    ]

    def is_approved(item: dict[str, Any]) -> bool:
        return item["status"] == "approved"

    gross = sum(item["amount_cents"] for item in rows)
    fees = sum(item["fee_cents"] for item in rows)
    net = sum(
        (item["net_cents"] if item["net_cents"] is not None else item["amount_cents"] - item["fee_cents"])
        for item in rows
    )
    approved = [item for item in rows if is_approved(item)]
    decided = [item for item in rows if item["status"] in ("approved", "rejected", "cancelled", "canceled")]
    by_status: dict[str, dict[str, Any]] = {}
    for item in rows:
        bucket = by_status.setdefault(item["status"], {"count": 0, "amount_cents": 0})
        bucket["count"] += 1
        bucket["amount_cents"] += item["amount_cents"]

    series = []
    for offset in range(13, -1, -1):
        day = now - offset * 86_400_000
        key = _parse_date(day)
        day_rows = [item for item in rows if item["date_created"] and _parse_date(item["date_created"]) == key]
        series.append(
            {
                "date": key,
                "label": datetime.fromtimestamp(day / 1000).strftime("%d/%m"),
                "count": len(day_rows),
                "gross_cents": sum(item["amount_cents"] for item in day_rows),
            }
        )

    return {
        "configured": policy["mp_configured"],
        "hint": policy["mp_hint"],
        "mode": policy["mode"],
        "source": source,
        "demo": source == "demo",
        "period_days": days,
        "last_sync_at": state["last_sync_at"] if state else None,
        "last_error": state["last_error"] if state else None,
        "totals": {
            "count": len(rows),
            "gross_cents": gross,
            "fee_cents": fees,
            "net_cents": net,
            "average_cents": (gross // len(rows)) if rows else 0,
            "approved": len(approved),
            "approval_rate": round(100 * len(approved) / len(decided)) if decided else 0,
            "unlinked": sum(1 for item in rows if not item["order_id"]),
        },
        "by_status": by_status,
        "series": series,
        "transactions": rows[:200],
    }


DEMO_AMOUNTS = [5480, 3900, 7700, 2900, 4200, 8800, 3200, 1890, 6900, 1200]


def seed_demo_transactions(conn: sqlite3.Connection) -> int:
    """Transações de exemplo, claramente marcadas como demonstração."""
    conn.execute("DELETE FROM mp_transactions WHERE source = 'demo'")
    orders = [
        dict(row)
        for row in conn.execute(
            "SELECT id, number FROM orders WHERE created_by = 'seed' ORDER BY number LIMIT 4"
        )
    ]

    now = _now()
    created = 0
    for index in range(28):
        amount = DEMO_AMOUNTS[index % len(DEMO_AMOUNTS)]
        day = index % 14
        status = "approved"
        if index % 11 == 0:
            status = "pending"
        elif index % 13 == 0:
            status = "rejected"
        elif index % 17 == 0:
            status = "refunded"

        fee = int(round(amount * 0.0099))
        net = amount - fee if status == "approved" else 0
        created_at = now - day * 86_400_000 - (index % 6) * 3_600_000
        order = orders[index % len(orders)] if index < 6 and orders else None
        payment_id = f"demo_mp_{index + 1:04d}"

        conn.execute(
            """
            INSERT INTO mp_transactions
              (id, status, status_detail, amount_cents, fee_cents, net_cents, currency,
               description, external_reference, order_id, payer_email, payment_method,
               date_created, date_approved, source, environment, raw_hash, synced_at)
            VALUES (?, ?, ?, ?, ?, ?, 'BRL', ?, ?, ?, ?, 'pix', ?, ?, 'demo', 'demo', ?, ?)
            """,
            (
                payment_id,
                status,
                "accredited" if status == "approved" else status,
                amount,
                fee,
                net,
                f"Pedido #{order['number']}" if order else "Venda no balcão",
                order["id"] if order else None,
                order["id"] if order else None,
                f"cliente{index % 5}@exemplo.com",
                created_at,
                created_at + 60_000 if status == "approved" else None,
                hashlib.sha256(payment_id.encode()).hexdigest(),
                now,
            ),
        )
        created += 1

    return created
