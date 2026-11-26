"""Intenção de pagamento e pagamento ao entregador.

O sistema reconhece o assunto nas mensagens do cliente e do atendente. Quando o
cliente escolhe Pix, o pedido continua em rascunho, com o pagamento a receber,
até o Mercado Pago confirmar ou o atendente declarar o recebimento. Quando o
cliente confirma que quer pagar ao entregador, o pedido aberto é iniciado em
produção, com a forma de pagamento registrada. O dinheiro é recebido na entrega.
"""

from __future__ import annotations

import re
import sqlite3
import time
from typing import Any, Iterable

from ..customers import payment_methods
from ..db import transaction
from ..kitchen import settings as kitchen_settings
from . import address as order_address
from . import delivery
from .repo import get_order, transition_order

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
DELIVERY_CHOICES = (
    "entregador",
    "no entregador",
    "ao entregador",
    "na entrega",
    "dinheiro",
    "cartao",
    "cartão",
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
    if value.strip(" .!,") in DELIVERY_CHOICES:
        return True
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

    # O pedido continua em rascunho. O Pix fica em "A receber" até a
    # confirmação automática ou a declaração do atendente.
    now = int(time.time() * 1000)
    with transaction(conn):
        conn.execute(
            "UPDATE orders SET payment_method = 'pix_static', updated_at = ? WHERE id = ?",
            (now, order["id"]),
        )
    payment_methods.remember_order(conn, order["id"], "pix_static")
    current = get_order(conn, order["id"]) or order
    return {
        "order_id": order["id"],
        "number": order["number"],
        "status": current["status"],
        "payment": "pix",
        "method": "pix_static",
        "payment_status": current.get("payment_status", "pending"),
        "moved": False,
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
    method = "card" if any("cartao" in text or "cartão" in text for text in texts) else "cash"
    values = conn.execute(
        """SELECT subtotal_cents, delivery_fee_cents, discount_cents
           FROM orders WHERE id = ?""",
        (order_id,),
    ).fetchone()
    fee = int(values["delivery_fee_cents"] or 0) if values is not None else 0
    if fee <= 0:
        fee = kitchen_settings.get_delivery_fee_cents(conn)
    total = (
        int(values["subtotal_cents"]) + fee - int(values["discount_cents"] or 0)
        if values is not None
        else fee
    )
    with transaction(conn):
        conn.execute(
            """UPDATE orders SET payment_method = ?, fulfillment = 'delivery',
                      delivery_fee_cents = ?, total_cents = ?, updated_at = ?
               WHERE id = ?""",
            (method, fee, total, int(time.time() * 1000), order_id),
        )
    payment_methods.remember_order(conn, order_id, method)

    current = get_order(conn, order_id)
    if current is None:
        return None
    address = order_address.address_for_order(conn, order_id)
    if address is None and current["status"] in ("draft", "quoted", "awaiting_payment"):
        if current["status"] == "draft":
            transition_order(
                conn, order_id, "quoted", actor="system", actor_ref="endereço pendente"
            )
        if current["status"] in ("draft", "quoted"):
            transition_order(
                conn,
                order_id,
                "awaiting_payment",
                actor="system",
                actor_ref="endereço pendente",
            )
        conn.execute(
            "UPDATE orders SET address_pending = 1, updated_at = ? WHERE id = ?",
            (int(time.time() * 1000), order_id),
        )
        order_address.request_address(conn, order_id)
        current = get_order(conn, order_id) or current
        return {
            "order_id": order_id,
            "number": current["number"],
            "status": current["status"],
            "payment": "delivery",
            "method": method,
            "payment_status": current["payment_status"],
            "started": False,
            "awaiting_address": True,
        }
    with transaction(conn):
        conn.execute(
            "UPDATE orders SET address_pending = 0 WHERE id = ?", (order_id,)
        )

    if current["status"] in (
        "paid_confirmed",
        "dispatched",
        "in_production",
        "ready",
        "out_for_delivery",
        "delivered",
        "picked_up",
    ):
        return {
            "order_id": order_id,
            "number": current["number"],
            "status": current["status"],
            "payment": "delivery",
            "method": method,
            "payment_status": current["payment_status"],
            "started": current["status"]
            in ("paid_confirmed", "dispatched", "in_production", "ready", "out_for_delivery", "delivered"),
        }

    updated = delivery.start_production(
        conn,
        order_id,
        actor_ref="cliente confirmou pagamento ao entregador",
    )
    return {
        "order_id": order_id,
        "number": updated["number"],
        "status": updated["status"],
        "payment": "delivery",
        "method": method,
        "payment_status": updated["payment_status"],
        "started": True,
    }
