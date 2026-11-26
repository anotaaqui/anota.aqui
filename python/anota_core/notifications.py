"""Avisos automáticos ao cliente a partir da mudança de status.

O aviso é criado na caixa de saída; o envio continua manual no WhatsApp.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

from .orders.repo import get_order
from .outbox import repo as outbox

# status -> (tema, event_key, texto)
TEMPLATES: dict[str, tuple[str, str, str]] = {
    "paid_confirmed": ("producao", "paid", "Pagamento confirmado! Seu pedido entrou na cozinha."),
    "in_production": ("producao", "in_production", "Seu pedido está em preparo."),
    "ready": ("entrega", "ready", "Seu pedido está pronto."),
    "out_for_delivery": ("entrega", "out_for_delivery", "Seu pedido saiu para entrega."),
    "delivered": ("posvenda", "delivered", "Pedido entregue. Como foi a experiência?"),
    "canceled": ("suporte", "canceled", "Seu pedido foi cancelado."),
    "refunded": ("pagamento", "refunded", "Seu pagamento foi estornado."),
}


def public_base() -> str:
    return os.environ.get("ANOTA_PUBLIC_URL", "").strip().rstrip("/")


def notify_transition(
    conn: sqlite3.Connection, order_id: str, status: str
) -> dict[str, Any] | None:
    spec = TEMPLATES.get(status)
    if spec is None:
        return None

    theme, event_key, text = spec
    order = get_order(conn, order_id)
    if order is None:
        return None

    exists = conn.execute(
        "SELECT 1 FROM outbox_items WHERE order_id = ? AND event_key = ?",
        (order_id, event_key),
    ).fetchone()
    if exists is not None:
        return None

    body = f"Pedido #{order['number']}: {text}"
    if status == "out_for_delivery":
        eta = order.get("eta_minutes") or 40
        body += f" Previsão: {eta} min."

    base = public_base()
    token = order.get("tracking_token")
    if base and token:
        body += f"\nAcompanhe: {base}/track/{token}"

    return outbox.enqueue(
        conn,
        theme=theme,
        customer_id=order["customer_id"],
        order_id=order_id,
        body=body,
        event_key=event_key,
        actor="system",
    )
