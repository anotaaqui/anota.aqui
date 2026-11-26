"""Captura de endereço, referência e acesso quando o cliente responde no WhatsApp."""

from __future__ import annotations

import re
import sqlite3
from typing import Any, Iterable

from . import address as order_address
from .address_parse import parse_address

TERMINAL_STATUSES = ("delivered", "picked_up", "canceled", "refunded")
ACCESS_WORDS = (
    "andar",
    "apto",
    "apartamento",
    "bloco",
    "elevador",
    "escada",
    "subir",
    "portao",
    "fundos",
    "sala",
    "casa",
)
REJECT_WORDS = (
    "nao",
    "sem referencia",
    "nao tenho",
    "nao sei",
    "nao precisa",
    "pode ser sem",
)
ORDER_WORDS = (
    "quero",
    "pedido",
    "pedir",
    "marmita",
    "prato",
    "cerveja",
    "latão",
    "latao",
    "brahma",
    "imperio",
    "império",
    "coca",
    "refrigerante",
    "suco",
    "agua",
    "água",
    "pix",
    "entregador",
    "total",
    "r$",
)


def _looks_like_order(text: str) -> bool:
    value = _normalize(text)
    return any(word in value for word in ORDER_WORDS)


def _normalize(text: str) -> str:
    return " ".join(str(text or "").strip().lower().split())


def _parts(text: str) -> list[str]:
    return [
        part.strip(" .;")
        for part in re.split(r"[,;\n]", text)
        if part.strip(" .;")
    ]


def _is_access(text: str) -> bool:
    value = _normalize(text)
    return any(word in value for word in ACCESS_WORDS)


def _reference(text: str) -> str | None:
    parts = [part for part in _parts(text) if not _is_access(part)]
    if not parts:
        return None
    value = ", ".join(parts)
    value = re.sub(
        r"(?i)^(ponto de refer[eê]ncia|refer[eê]ncia)\s*[:\-]?\s*", "", value
    )
    value = value.strip(" .;")
    return value[:160] or None


def _access(text: str) -> str | None:
    parts = [part for part in _parts(text) if _is_access(part)]
    if not parts:
        return None
    return ", ".join(parts)[:200]


def apply(
    conn: sqlite3.Connection,
    thread_id: str,
    texts: Iterable[str] | None,
) -> dict[str, Any] | None:
    body = [str(text or "").strip() for text in (texts or []) if str(text or "").strip()]
    if not body:
        return None
    customer = conn.execute(
        "SELECT customer_id FROM whatsapp_threads WHERE id = ?", (thread_id,)
    ).fetchone()
    if customer is None:
        return None
    order = conn.execute(
        """SELECT id, number, address_id FROM orders
           WHERE customer_id = ?
             AND status NOT IN ('delivered','picked_up','canceled','refunded')
           ORDER BY created_at DESC LIMIT 1""",
        (customer["customer_id"],),
    ).fetchone()
    if order is None:
        return None

    text = " ".join(body)
    lowered = _normalize(text)
    parsed = parse_address(body)

    if order["address_id"]:
        current = conn.execute(
            "SELECT * FROM addresses WHERE id = ?", (order["address_id"],)
        ).fetchone()
        if current is None:
            return None
        data = dict(current)
        changed = False
        if parsed:
            data.update(parsed)
            changed = True
        if not current["reference"] and not any(
            word in lowered for word in REJECT_WORDS
        ) and not _looks_like_order(text):
            reference = _reference(text)
            if reference:
                data["reference"] = reference
                changed = True
        if not current["access_notes"]:
            access = _access(text)
            if access:
                data["access_notes"] = access
                changed = True
        if not changed:
            return None
        try:
            saved = order_address.set_address(
                conn, order["id"], data, actor_ref="cliente:whatsapp"
            )
        except order_address.AddressError:
            return None
        return {
            "order_id": order["id"],
            "number": order["number"],
            "address": saved,
            "updated": True,
        }

    if parsed is None:
        return None
    data = dict(parsed)
    reference = _reference(text)
    if reference and not _is_access(reference):
        data["reference"] = reference
    access = _access(text)
    if access:
        data["access_notes"] = access
    try:
        saved = order_address.set_address(
            conn, order["id"], data, actor_ref="cliente:whatsapp"
        )
    except order_address.AddressError:
        return None
    return {
        "order_id": order["id"],
        "number": order["number"],
        "address": saved,
    }
