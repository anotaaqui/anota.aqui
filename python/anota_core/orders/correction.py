"""Rotina de conferência e correção de total e mensagem errada.

O total do pedido é sempre derivado de subtotal + taxa de entrega - desconto
confirmado pelo operador. Desconto sem registro do operador não é aceito. Quando
o total não fecha, a rotina pode corrigir o pedido e avisar o cliente.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from typing import Any

from ..ai import deepseek as ai_deepseek
from ..ai import settings as ai_settings
from ..alerts import add as add_alert
from ..kitchen import settings as kitchen_settings
from ..money import brl_to_cents, cents_to_brl
from ..outbox import repo as outbox
from .repo import get_order

MONEY_RE = re.compile(r"R\$\s*([\d.]+,\d{2}|\d+(?:\.\d{2})?)")
TERMINAL = ("delivered", "picked_up", "canceled", "refunded")


def _now() -> int:
    return int(time.time() * 1000)


def _has_operator_discount(conn: sqlite3.Connection, order_id: str) -> bool:
    rows = conn.execute(
        "SELECT meta_json FROM order_events WHERE order_id = ? AND meta_json IS NOT NULL",
        (order_id,),
    ).fetchall()
    for row in rows:
        try:
            meta = json.loads(row["meta_json"])
        except (TypeError, ValueError):
            continue
        if meta.get("adjustment") == "discount" and str(
            meta.get("reason") or ""
        ).strip():
            return True
    return False


def inspect_order(conn: sqlite3.Connection, order_id: str) -> dict[str, Any]:
    order = get_order(conn, order_id)
    if order is None:
        raise ValueError("pedido não encontrado")
    subtotal = int(order["subtotal_cents"] or 0)
    fee = int(order["delivery_fee_cents"] or 0)
    discount = int(order["discount_cents"] or 0)
    total = int(order["total_cents"] or 0)
    issues: list[str] = []

    if discount and not _has_operator_discount(conn, order_id):
        issues.append("desconto sem confirmação do operador")
        discount = 0

    if order["fulfillment"] == "delivery" and fee <= 0:
        fee = kitchen_settings.get_delivery_fee_cents(conn)
        issues.append("taxa de entrega padrão ausente")

    expected = max(0, subtotal + fee - discount)
    if expected != total:
        issues.append("total não fecha com itens, taxa e desconto")

    return {
        "order": order,
        "subtotal_cents": subtotal,
        "delivery_fee_cents": fee,
        "discount_cents": discount,
        "total_cents": expected,
        "issues": issues,
        "ok": not issues,
    }


def _recent_totals(conn: sqlite3.Connection, order: dict[str, Any]) -> list[int]:
    values: list[int] = []
    rows = conn.execute(
        """SELECT body FROM whatsapp_messages
           WHERE thread_id = (
               SELECT id FROM whatsapp_threads WHERE customer_id = ?
               ORDER BY updated_at DESC LIMIT 1
           ) AND direction = 'out'
           ORDER BY COALESCE(sent_at, created_at) DESC, created_at DESC LIMIT 6""",
        (order["customer_id"],),
    ).fetchall()
    for row in rows:
        body = str(row["body"] or "")
        if "total" not in body.lower():
            continue
        for value in MONEY_RE.findall(body):
            try:
                values.append(brl_to_cents(value))
            except (TypeError, ValueError):
                continue
    return values


def correction_message(info: dict[str, Any], conn: sqlite3.Connection | None = None) -> str:
    total = cents_to_brl(info["total_cents"])
    subtotal = cents_to_brl(info["subtotal_cents"])
    fee = cents_to_brl(info["delivery_fee_cents"])
    previous = cents_to_brl(int(info["order"]["total_cents"] or 0))
    if conn is not None and ai_settings.ready(conn):
        try:
            customer = conn.execute(
                "SELECT name FROM customers WHERE id = ?",
                (info["order"]["customer_id"],),
            ).fetchone()
            return ai_deepseek.suggest_correction(
                ai_settings.get(conn),
                ai_settings.get_key(conn),
                contact_name=str(customer["name"] if customer else ""),
                subtotal=subtotal,
                delivery_fee=fee,
                total=total,
                previous_total=previous,
                reason="; ".join(info["issues"]),
                has_discount=info["discount_cents"] > 0,
                discount=cents_to_brl(info["discount_cents"]),
            )
        except Exception:  # noqa: BLE001
            pass
    if info["delivery_fee_cents"] > 0:
        detail = f" ({subtotal} dos itens + {fee} de taxa de entrega)"
    else:
        detail = ""
    return (
        f"Desculpe a informação errada sobre o total. "
        f"O valor correto do seu pedido é {total}{detail}. Pode confirmar?"
    )


def correct_order(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    notify: bool = True,
    force: bool = False,
    actor_ref: str = "correção de total",
) -> dict[str, Any]:
    info = inspect_order(conn, order_id)
    order = info["order"]
    previous_total = int(order["total_cents"] or 0)
    if info["issues"]:
        conn.execute(
            """UPDATE orders SET subtotal_cents = ?, delivery_fee_cents = ?,
                      discount_cents = ?, total_cents = ?, updated_at = ?
               WHERE id = ?""",
            (
                info["subtotal_cents"],
                info["delivery_fee_cents"],
                info["discount_cents"],
                info["total_cents"],
                _now(),
                order_id,
            ),
        )
        conn.execute(
            """UPDATE notifications SET read_at = ?
               WHERE kind = 'system' AND ref LIKE ? AND read_at IS NULL""",
            (_now(), f"correction:{order_id}:%"),
        )
    message_id = None
    if notify and (info["issues"] or force) and order["status"] not in TERMINAL:
        body = correction_message(info, conn)
        existing = conn.execute(
            """SELECT id FROM outbox_items
               WHERE order_id = ? AND event_key = 'correction'
               ORDER BY created_at DESC LIMIT 1""",
            (order_id,),
        ).fetchone()
        if existing is not None:
            conn.execute(
                """UPDATE outbox_items
                   SET body = ?, status = 'queued', inserted_at = NULL,
                       sent_at = NULL, sent_evidence = NULL, blocked_reason = NULL,
                       attempts = 0, updated_at = ?
                   WHERE id = ?""",
                (body, _now(), existing["id"]),
            )
            message_id = existing["id"]
        else:
            item = outbox.enqueue(
                conn,
                theme="pedido",
                customer_id=order["customer_id"],
                order_id=order_id,
                body=body,
                event_key="correction",
                priority=5,
                actor="human" if actor_ref else "system",
            )
            message_id = item["id"]
    return {
        "changed": bool(info["issues"]),
        "issues": info["issues"],
        "previous_total_cents": previous_total,
        "total_cents": info["total_cents"],
        "message_id": message_id,
    }


def alert_issues(conn: sqlite3.Connection, *, limit: int = 10) -> int:
    """Cria um aviso por pedido inconsistente, sem alterar o pedido."""
    rows = conn.execute(
        """SELECT id, number FROM orders
           WHERE status NOT IN ('delivered','picked_up','canceled','refunded')
           ORDER BY created_at DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    created = 0
    for row in rows:
        info = inspect_order(conn, row["id"])
        if info["ok"]:
            continue
        signature = "; ".join(info["issues"])
        add_alert(
            conn,
            kind="system",
            ref=f"correction:{row['id']}:{signature}",
            title=f"Conferir total do pedido #{row['number']}",
            body=(
                f"{signature}. Total atual {cents_to_brl(int(info['order']['total_cents']))}; "
                f"correto {cents_to_brl(int(info['total_cents']))}. "
                "Use Corrigir total para ajustar e avisar o cliente."
            ),
            payload={"order_id": row["id"], "order_number": row["number"]},
        )
        created += 1
    return created
