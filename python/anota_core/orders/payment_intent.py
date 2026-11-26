"""Intenção de pagamento e pagamento ao entregador.

O sistema reconhece o assunto nas mensagens do cliente e do atendente. Quando o
cliente confirma que quer pagar ao entregador, o pedido aberto é iniciado em
produção, com a forma de pagamento registrada. O dinheiro é recebido na entrega.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from typing import Any, Iterable

from ..notifications import notify_transition
from .repo import confirm_payment, get_order, transition_order

PIX_PHRASES = (
    "vou pagar",
    "vou fazer o pix",
    "vou fazer um pix",
    "vou fazer pix",
    "faco o pix",
    "faco um pix",
    "vou te pagar",
    "vou transferir",
    "manda o pix",
    "manda a chave",
    "qual a chave",
    "me passa a chave",
    "manda o qr",
    "me manda o qr",
    "gera o pix",
    "gerar o pix",
    "pode gerar o pix",
    "pode cobrar",
    "vou pagar agora",
    "fiz o pix",
    "ja paguei",
    "paguei no pix",
    "paguei",
    "pagamento via pix",
)

DELIVERY_PHRASES = (
    "pagamento ao entregador",
    "pagar ao entregador",
    "pago ao entregador",
    "pagamento na entrega",
    "pagar na entrega",
    "pago na entrega",
    "pagar pro entregador",
    "pagar para o entregador",
    "dinheiro na entrega",
    "cartao na entrega",
    "cartão na entrega",
    "cobrar na entrega",
    "pago quando chegar",
    "pagar quando chegar",
)

CONFIRM_PHRASES = (
    "pode ser",
    "combinado",
    "fechado",
    "certinho",
    "vou pagar",
    "vou pagar na entrega",
    "pago na entrega",
    "sim",
    "ok",
    "beleza",
    "tudo bem",
    "ta bom",
    "tá bom",
    "esta bom",
    "está bom",
    "pode",
    "claro",
    "com certeza",
    "isso",
    "perfeito",
    "show",
)


def _normalize(text: str) -> str:
    value = re.sub(r"\s+", " ", (text or "").strip().lower())
    for source, target in (
        ("á", "a"), ("à", "a"), ("ã", "a"), ("â", "a"),
        ("é", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"),
        ("ô", "o"), ("õ", "o"), ("ú", "u"), ("ç", "c"),
    ):
        value = value.replace(source, target)
    return value


def _has(text: str, phrases: Iterable[str]) -> bool:
    return any(phrase in text for phrase in phrases)


def looks_like_payment(text: str) -> bool:
    value = _normalize(text)
    return bool(value) and _has(value, PIX_PHRASES)


def looks_like_delivery_payment(text: str) -> bool:
    value = _normalize(text)
    if not value:
        return False
    if _has(value, DELIVERY_PHRASES):
        return True
    payment_words = ("pagar", "pagamento", "pago", "dinheiro", "cartao", "cartão")
    return "entregador" in value and any(word in value for word in payment_words)


def _open_order(conn: sqlite3.Connection, customer_id: str) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT id, number, status FROM orders
           WHERE customer_id = ? AND status IN ('draft', 'quoted', 'awaiting_payment')
           ORDER BY created_at DESC LIMIT 1""",
        (customer_id,),
    ).fetchone()


def apply(
    conn: sqlite3.Connection,
    thread_id: str,
    texts: Iterable[str] | None = None,
    outbound_texts: Iterable[str] | None = None,
) -> dict[str, Any] | None:
    customer = conn.execute(
        "SELECT customer_id FROM whatsapp_threads WHERE id = ?", (thread_id,)
    ).fetchone()
    if customer is None:
        return None

    if texts is None:
        rows = conn.execute(
            """SELECT body FROM whatsapp_messages
               WHERE thread_id = ? AND direction = 'in'
               ORDER BY COALESCE(sent_at, created_at) DESC, created_at DESC LIMIT 4""",
            (thread_id,),
        ).fetchall()
        texts = [row["body"] for row in rows]
    inbound = [_normalize(text) for text in texts]
    outbound = [_normalize(text) for text in (outbound_texts or [])]
    combined = inbound + outbound

    delivery_mentioned = any(looks_like_delivery_payment(text) for text in combined)
    inbound_delivery = any(looks_like_delivery_payment(text) for text in inbound)
    inbound_pix = any(looks_like_payment(text) for text in inbound)
    customer_confirmed = any(_has(text, CONFIRM_PHRASES) for text in inbound)

    if inbound_delivery or (delivery_mentioned and customer_confirmed and not inbound_pix):
        return _start_delivery(conn, customer["customer_id"], combined)
    if delivery_mentioned and not inbound_pix:
        return {"delivery_pending": True}

    if not inbound_pix:
        return None

    order = _open_order(conn, customer["customer_id"])
    if order is None:
        return None
    if order["status"] == "awaiting_payment":
        return {"order_id": order["id"], "number": order["number"], "status": "awaiting_payment", "moved": False}

    if order["status"] == "draft":
        transition_order(
            conn,
            order["id"],
            "quoted",
            actor="system",
            actor_ref="cliente confirmou intenção de pagamento",
        )
    updated = transition_order(
        conn,
        order["id"],
        "awaiting_payment",
        actor="system",
        actor_ref="cliente confirmou intenção de pagamento",
    )
    return {
        "order_id": updated["id"],
        "number": updated["number"],
        "status": updated["status"],
        "moved": True,
    }


def _start_delivery(
    conn: sqlite3.Connection,
    customer_id: str,
    texts: list[str],
) -> dict[str, Any] | None:
    order = _open_order(conn, customer_id)
    if order is None:
        return None
    order_id = order["id"]
    if order["status"] == "draft":
        transition_order(conn, order_id, "quoted", actor="system", actor_ref="pagamento ao entregador")
    if order["status"] in ("draft", "quoted"):
        transition_order(conn, order_id, "awaiting_payment", actor="system", actor_ref="pagamento ao entregador")

    current = get_order(conn, order_id)
    if current is None:
        return None
    if current["status"] in ("paid_confirmed",):
        transition_order(conn, order_id, "dispatched", actor="human", actor_ref="pagamento ao entregador")
        updated = transition_order(conn, order_id, "in_production", actor="human", actor_ref="pagamento ao entregador")
        notify_transition(conn, order_id, "in_production")
        return {
            "order_id": order_id,
            "number": updated["number"],
            "status": updated["status"],
            "payment": "delivery",
            "started": True,
        }
    if current["status"] in ("dispatched", "in_production", "ready", "out_for_delivery", "delivered", "picked_up"):
        return {
            "order_id": order_id,
            "number": current["number"],
            "status": current["status"],
            "payment": "delivery",
            "started": current["status"] in ("in_production", "ready", "out_for_delivery", "delivered"),
        }

    method = "card" if any("cartao" in text or "cartão" in text for text in texts) else "cash"
    declaration = "Cliente confirmou pagamento ao entregador."
    updated = confirm_payment(
        conn,
        order_id,
        amount_cents=int(current["total_cents"]),
        method=method,
        actor="human",
        actor_ref=declaration,
        source="manual",
        payload_hash=hashlib.sha256(declaration.encode("utf-8")).hexdigest(),
    )
    transition_order(conn, order_id, "dispatched", actor="human", actor_ref=declaration)
    updated = transition_order(conn, order_id, "in_production", actor="human", actor_ref=declaration)
    notify_transition(conn, order_id, "in_production")
    return {
        "order_id": order_id,
        "number": updated["number"],
        "status": updated["status"],
        "payment": "delivery",
        "method": method,
        "started": True,
    }
