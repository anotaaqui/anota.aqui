"""Detecção e criação de pedidos a partir da conversa.

A LLM propõe itens por ID; este módulo valida no banco, calcula preços,
desconto e total e cria o rascunho. Nenhum preço vem do modelo.
"""

from __future__ import annotations

import sqlite3
import time
import unicodedata
from typing import Any

from ..ai import orders as ai_orders
from ..ai import settings as ai_settings
from ..catalog import context as catalog_context
from ..db import transaction
from ..ids import uuid7
from ..kitchen import settings as kitchen_settings
from ..whatsapp import contacts
from . import address as order_address
from .address_parse import parse_address
from .repo import create_order, transition_order

EDITABLE_STATUSES = ("draft", "quoted", "awaiting_payment")
TERMINAL_STATUSES = ("delivered", "picked_up", "canceled", "refunded")
BROWSE_HINTS = (
    "quero ver",
    "quero saber",
    "quais as opcoes",
    "todas as opcoes",
    "todos as opcoes",
    "mais opcoes",
    "o que tem",
    "quanto custa",
    "qual o preco",
    "precos",
    "cardapio",
    "me mostra",
    "me mostre",
    "quero todos",
    "quero todas",
)
COMMIT_HINTS = (
    "quero pedir",
    "vou querer",
    "pode mandar",
    "manda",
    "me ve",
    "quero uma",
    "quero duas",
    "quero 1",
    "quero 2",
    "quero 3",
)
CANCEL_HINTS = ("cancela", "cancelar", "desisti", "nao quero mais o pedido")
ORDER_HINTS = (
    "pedido",
    "quero",
    "gostaria",
    "marmita",
    "prato",
    "bebida",
    "coca",
    "combo",
    "cardapio",
    "menu",
    "entregador",
    "pix",
    "frango",
    "porcao",
    "sobremesa",
    "lanche",
    "retirada",
    "entrega",
)


class OrderAIError(RuntimeError):
    pass


def _now() -> int:
    return int(time.time() * 1000)


def _customer(conn: sqlite3.Connection, thread_id: str) -> sqlite3.Row:
    row = conn.execute(
        """SELECT c.id, c.name, c.phone_e164
           FROM whatsapp_threads t JOIN customers c ON c.id = t.customer_id
           WHERE t.id = ?""",
        (thread_id,),
    ).fetchone()
    if row is None:
        raise OrderAIError("conversa não encontrada")
    return row


def _recent_orders(conn: sqlite3.Connection, customer_id: str, limit: int = 5) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT id, number, status, total_cents, delivery_fee_cents, discount_cents,
                  notes, created_at
           FROM orders WHERE customer_id = ?
           ORDER BY created_at DESC LIMIT ?""",
        (customer_id, limit),
    ).fetchall()
    result = []
    for row in rows:
        items = conn.execute(
            """SELECT item_id, name_snapshot, unit_price_cents, qty, notes, station_id
               FROM order_items WHERE order_id = ?""",
            (row["id"],),
        ).fetchall()
        result.append({**dict(row), "items": [dict(item) for item in items]})
    return result


def _heuristic_fulfillment(messages: list[dict[str, Any]]) -> str | None:
    text = " ".join(str(message.get("body") or "") for message in messages[-6:]).lower()
    if any(word in text for word in ("retirar", "retirada", "buscar", "vou buscar")):
        return "pickup"
    if any(word in text for word in ("entregar", "entrega", "entregador")):
        return "delivery"
    return None


def detect(conn: sqlite3.Connection, thread_id: str) -> dict[str, Any]:
    if not ai_settings.ready(conn):
        raise OrderAIError("ative a triagem com LLM em Ajustes para detectar pedidos")

    customer = _customer(conn, thread_id)
    if contacts.get_kind(conn, customer["id"]) != "customer":
        raise OrderAIError("esta conversa não é de cliente; detecção de pedido desativada")
    messages = [
        dict(row)
        for row in conn.execute(
            """SELECT direction, body FROM whatsapp_messages
               WHERE thread_id = ?
               ORDER BY COALESCE(sent_at, created_at) DESC, created_at DESC
               LIMIT 16""",
            (thread_id,),
        ).fetchall()
    ]
    messages.reverse()
    recent = _recent_orders(conn, customer["id"])
    settings = ai_settings.get(conn)
    key = ai_settings.get_key(conn)
    extraction = ai_orders.extract(
        settings,
        key,
        contact_name=customer["name"],
        messages=messages,
        menu=catalog_context.menu_context(conn),
        recent_orders=[
            {
                "number": order["number"],
                "status": order["status"],
                "total_cents": order["total_cents"],
                "created_at": order["created_at"],
                "items": order["items"],
            }
            for order in recent
        ],
    )

    intent = extraction["intent"]
    reference = _reference_order(recent, extraction.get("reference_order"))
    address = extraction.get("address")
    if not isinstance(address, dict) or not address.get("street"):
        address = parse_address(
            [str(message.get("body") or "") for message in messages]
        )
    fulfillment = extraction.get("fulfillment") or _heuristic_fulfillment(messages)
    if address and not fulfillment:
        fulfillment = "delivery"
    if intent == "not_order":
        return {
            "intent": "not_order",
            "reference_order": None,
            "items": [],
            "subtotal_cents": 0,
            "delivery_fee_cents": 0,
            "discount_cents": 0,
            "total_cents": 0,
            "notes": extraction.get("notes"),
            "fulfillment": fulfillment,
            "address": address,
            "confidence": extraction.get("confidence", 0),
            "contact": dict(customer),
            "reason": "A conversa não parece um pedido.",
        }

    if intent == "repeat_order" and reference is not None:
        items = _items_from_reference(reference)
        fee = int(reference.get("delivery_fee_cents") or 0)
    else:
        items = _validate_items(conn, extraction.get("items") or [])
        fee = int(reference.get("delivery_fee_cents") or 0) if reference else 0

    if not items:
        return {
            "intent": "not_order",
            "reference_order": reference["number"] if reference else None,
            "items": [],
            "subtotal_cents": 0,
            "delivery_fee_cents": 0,
            "discount_cents": 0,
            "total_cents": 0,
            "notes": extraction.get("notes"),
            "fulfillment": fulfillment,
            "address": address,
            "confidence": extraction.get("confidence", 0),
            "contact": dict(customer),
            "reason": "Nenhum item do cardápio foi identificado no pedido.",
        }

    subtotal = sum(int(item["unit_price_cents"]) * int(item["qty"]) for item in items)
    stated_total = extraction.get("stated_total_cents")
    discount = int(extraction.get("discount_cents") or 0)
    if stated_total and stated_total <= subtotal + fee:
        discount = subtotal + fee - stated_total
    discount = max(0, min(discount, subtotal + fee))
    total = subtotal + fee - discount

    return {
        "intent": intent,
        "reference_order": reference["number"] if reference else extraction.get("reference_order"),
        "items": items,
        "subtotal_cents": subtotal,
        "delivery_fee_cents": fee,
        "discount_cents": discount,
        "total_cents": total,
        "notes": extraction.get("notes"),
        "fulfillment": fulfillment,
        "address": address,
        "confidence": extraction.get("confidence", 0),
        "contact": dict(customer),
    }


def commit(conn: sqlite3.Connection, thread_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    customer = _customer(conn, thread_id)
    if contacts.get_kind(conn, customer["id"]) != "customer":
        raise OrderAIError("esta conversa não é de cliente; pedido não criado")
    items = _validate_items(conn, payload.get("items") or [])
    if not items:
        raise OrderAIError("pedido sem itens válidos do cardápio")

    subtotal = sum(int(item["unit_price_cents"]) * int(item["qty"]) for item in items)
    fee = max(0, int(payload.get("delivery_fee_cents") or 0))
    if payload.get("fulfillment") == "delivery" and fee <= 0:
        fee = kitchen_settings.get_delivery_fee_cents(conn)
    discount = max(0, int(payload.get("discount_cents") or 0))
    discount = min(discount, subtotal + fee)

    intent = str(payload.get("intent") or "new_order")
    reference_number = payload.get("reference_order")
    reference = None
    if intent in {"repeat_order", "order_update"} and reference_number:
        reference = conn.execute(
            "SELECT * FROM orders WHERE customer_id = ? AND number = ?",
            (customer["id"], int(reference_number)),
        ).fetchone()

    if intent == "order_update" and reference is not None and reference["status"] in EDITABLE_STATUSES:
        now = _now()
        with transaction(conn):
            conn.execute("DELETE FROM order_items WHERE order_id = ?", (reference["id"],))
            for item in items:
                conn.execute(
                    """INSERT INTO order_items
                       (id, order_id, item_id, name_snapshot, unit_price_cents, qty, notes, station_id, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        uuid7(now),
                        reference["id"],
                        item.get("item_id"),
                        item["name"],
                        int(item["unit_price_cents"]),
                        int(item["qty"]),
                        item.get("notes"),
                        item.get("station_id"),
                        now,
                    ),
                )
            conn.execute(
                """UPDATE orders SET subtotal_cents = ?, delivery_fee_cents = ?, discount_cents = ?,
                          total_cents = ?, notes = ?, fulfillment = ?,
                          address_pending = ?, updated_at = ?
                   WHERE id = ?""",
                (
                    subtotal,
                    fee,
                    discount,
                    subtotal + fee - discount,
                    payload.get("notes"),
                    payload.get("fulfillment"),
                    1
                    if payload.get("fulfillment") == "delivery"
                    and not payload.get("address")
                    else 0,
                    now,
                    reference["id"],
                ),
            )
        address = payload.get("address")
        if isinstance(address, dict) and address.get("street"):
            try:
                order_address.set_address(
                    conn, reference["id"], address, actor_ref="ia:pedido"
                )
            except order_address.AddressError:
                pass
        # O pedido continua em rascunho até o pagamento ser confirmado.
        return {
            "order_id": reference["id"],
            "number": reference["number"],
            "total_cents": subtotal + fee - discount,
            "updated": True,
        }

    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=items,
        delivery_fee_cents=fee,
        discount_cents=discount,
        notes=payload.get("notes"),
        created_by="ia:pedido",
    )
    conn.execute(
        "UPDATE orders SET fulfillment = ?, address_pending = ? WHERE id = ?",
        (
            payload.get("fulfillment"),
            1
            if payload.get("fulfillment") == "delivery"
            and not payload.get("address")
            else 0,
            order["id"],
        ),
    )
    address = payload.get("address")
    if isinstance(address, dict) and address.get("street"):
        try:
            order_address.set_address(
                conn, order["id"], address, actor_ref="ia:pedido"
            )
        except order_address.AddressError:
            pass
    # O pedido nasce em rascunho. Só entra na cozinha depois do pagamento.
    return {
        "order_id": order["id"],
        "number": order["number"],
        "total_cents": order["total_cents"],
        "updated": False,
    }


def auto_create(conn: sqlite3.Connection, thread_id: str, texts: list[str]) -> dict[str, Any] | None:
    """Cria ou atualiza o pedido aberto a partir de uma mensagem de pedido.

    Só roda quando há mensagem nova, a LLM está configurada e o cliente não tem
    pedido em produção/entrega. Não confirma pagamento nem envia mensagem.
    """
    if not ai_settings.ready(conn):
        return None
    customer = _customer(conn, thread_id)
    active = conn.execute(
        """SELECT id, number, status FROM orders
           WHERE customer_id = ? AND status NOT IN ('delivered','picked_up','canceled','refunded')
           ORDER BY created_at DESC LIMIT 1""",
        (customer["id"],),
    ).fetchone()
    if active is not None and active["status"] not in EDITABLE_STATUSES:
        return None

    normalized = " ".join(
        unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
        for text in texts
    )
    if not any(hint in normalized for hint in ORDER_HINTS):
        return None
    if any(hint in normalized for hint in CANCEL_HINTS):
        return None
    if any(hint in normalized for hint in BROWSE_HINTS) and not any(
        hint in normalized for hint in COMMIT_HINTS
    ):
        return None

    proposal = detect(conn, thread_id)
    if proposal.get("intent") not in ("new_order", "repeat_order", "order_update"):
        return None
    if not proposal.get("items"):
        return None

    editable = active is not None and active["status"] in EDITABLE_STATUSES
    payload = {
        "intent": "order_update" if editable else "new_order",
        "reference_order": active["number"] if editable else None,
        "items": [
            {
                "id": item["item_id"],
                "qty": item["qty"],
                "notes": item.get("notes"),
            }
            for item in proposal["items"]
        ],
        "notes": proposal.get("notes"),
        "fulfillment": proposal.get("fulfillment"),
        "address": proposal.get("address"),
        "delivery_fee_cents": int(proposal.get("delivery_fee_cents") or 0),
        "discount_cents": int(proposal.get("discount_cents") or 0),
    }
    result = commit(conn, thread_id, payload)
    return {**result, "auto": True}


def _reference_order(recent: list[dict[str, Any]], number: Any) -> dict[str, Any] | None:
    if number:
        try:
            wanted = int(number)
        except (TypeError, ValueError):
            wanted = None
        if wanted is not None:
            for order in recent:
                if int(order["number"]) == wanted:
                    return order
    return recent[0] if recent else None


def _items_from_reference(order: dict[str, Any]) -> list[dict[str, Any]]:
    items = []
    for item in order.get("items") or []:
        if not item.get("item_id"):
            continue
        items.append(
            {
                "item_id": item["item_id"],
                "name": item["name_snapshot"],
                "unit_price_cents": int(item["unit_price_cents"]),
                "qty": int(item["qty"]),
                "notes": item.get("notes"),
                "station_id": item.get("station_id"),
            }
        )
    return items


def _validate_items(conn: sqlite3.Connection, proposed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ids = []
    for item in proposed:
        item_id = str(item.get("id") or "").strip()
        if item_id and item_id not in ids:
            ids.append(item_id)
    rows = {row["id"]: row for row in catalog_context.items_by_ids(conn, ids)}
    items = []
    for item in proposed:
        row = rows.get(str(item.get("id") or ""))
        if row is None or not row.get("active"):
            continue
        try:
            qty = int(item.get("qty") or 1)
        except (TypeError, ValueError):
            qty = 1
        qty = max(1, min(20, qty))
        notes = str(item.get("notes") or "").strip()[:160] or None
        items.append(
            {
                "item_id": row["id"],
                "name": row["name"],
                "unit_price_cents": int(row["price_cents"]),
                "qty": qty,
                "notes": notes,
                "station_id": row.get("station_id"),
            }
        )
    return items
