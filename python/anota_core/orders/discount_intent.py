"""Desconto declarado pelo atendente no WhatsApp.

Reconhece mensagens do atendente com desconto em porcentagem, desconto em reais
ou valor final. Antes de alterar, o total atual é exibido na notificação.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from typing import Any, Iterable

from ..alerts import add as add_alert
from ..money import brl_to_cents, cents_to_brl
from ..payments import service as payments
from . import adjust

PERCENT_RE = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s*%")
MONEY_RE = re.compile(r"(?:r\$\s*)?(\d[\d.]*(?:,\d{1,2})?|\d+(?:\.\d{1,2})?)")
FINAL_PHRASES = (
    "fecha em",
    "fechar em",
    "fica em",
    "ficar em",
    "deixa por",
    "deixar por",
    "faco por",
    "fazer por",
    "sai por",
    "sair por",
    "por apenas",
    "hoje fica",
    "valor final",
    "total final",
)
WEAK_FINAL_WORDS = ("apenas", "somente", "sera", "so ")
MONEY_HINTS = ("pedido", "valor", "total", "reais", "real", "r$")
DISCOUNT_WORDS = (
    "desconto",
    "abate",
    "abater",
    "tira",
    "tirar",
    "cortesia",
)
WEAK_FINAL_RE = re.compile(
    r"\b(?:apenas|somente|sera|so)\s+(?:r\$\s*)?\d", re.IGNORECASE
)
ADDRESS_GUARD_RE = re.compile(
    r"\b(?:endereco|apto|apartamento|andar|elevador|escada|referencia|rua|avenida|"
    r"estrada|numero|bairro|cidade|cep|portao|subir|cozinha)\b"
)
NEGATIONS = (
    "sem desconto",
    "nenhum desconto",
    "nao tem desconto",
    "nao da desconto",
    "nao posso dar desconto",
    "nao consigo dar desconto",
    "desconto nao",
    "sem abater",
)
REASONS = (
    ("aniversario", "aniversário"),
    ("cliente fiel", "cliente fiel"),
    ("sempre compra", "cliente fiel"),
    ("cliente antigo", "cliente fiel"),
    ("fidelidade", "cliente fiel"),
    ("promocao", "promoção"),
    ("cortesia", "cortesia"),
)


def _normalize(text: str) -> str:
    value = " ".join((text or "").strip().lower().split())
    return (
        unicodedata.normalize("NFKD", value)
        .encode("ascii", "ignore")
        .decode()
    )


def _reason(text: str) -> str | None:
    value = _normalize(text)
    for token, label in REASONS:
        if token in value:
            return label
    return None


def detect(text: str) -> dict[str, Any] | None:
    raw = (text or "").strip()
    value = _normalize(raw)
    if not value or "?" in value:
        return None
    if any(token in value for token in NEGATIONS):
        return None

    final = any(phrase in value for phrase in FINAL_PHRASES) or bool(
        WEAK_FINAL_RE.search(value)
    )
    explicit = any(word in value for word in DISCOUNT_WORDS) or "%" in value
    strong_final = any(phrase in value for phrase in FINAL_PHRASES)
    if (
        ADDRESS_GUARD_RE.search(value)
        and not explicit
        and not strong_final
    ):
        return None
    has_context = final or explicit
    if not has_context:
        return None

    percent_match = PERCENT_RE.search(value)
    if percent_match is not None:
        return {
            "percent": percent_match.group(1).replace(",", "."),
            "reason": _reason(raw),
            "raw": raw,
        }

    money_matches = list(MONEY_RE.finditer(value))
    if not money_matches:
        return None

    # "de R$ 45 por R$ 30" ou "fecha em 30": o último valor é o total final.
    if final:
        amount = brl_to_cents(money_matches[-1].group(1))
        return {
            "final_total_cents": amount,
            "reason": _reason(raw),
            "raw": raw,
        }

    # "desconto de 5", "tira 5 reais": valor abatido.
    if any(word in value for word in DISCOUNT_WORDS) and (
        "reais" in value or "real" in value or "r$" in value or "desconto" in value
    ):
        amount = brl_to_cents(money_matches[0].group(1))
        return {
            "discount_cents": amount,
            "reason": _reason(raw),
            "raw": raw,
        }

    return None


def _open_order(conn: sqlite3.Connection, customer_id: str) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT id, number, status, subtotal_cents, delivery_fee_cents,
                  discount_cents, total_cents, payment_status, payment_method
           FROM orders
           WHERE customer_id = ? AND status NOT IN ('delivered','picked_up','canceled','refunded')
           ORDER BY created_at DESC LIMIT 1""",
        (customer_id,),
    ).fetchone()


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
    order = _open_order(conn, customer["customer_id"])
    if order is None:
        return None
    if order["payment_status"] != "pending":
        return None
    if order["status"] not in adjust.ADJUSTABLE_STATUSES:
        return None

    intent = None
    for text in body:
        proposal = detect(text)
        if proposal is not None:
            intent = proposal
    if intent is None:
        return None

    previous_total = int(order["total_cents"])
    kwargs: dict[str, Any] = {"reason": intent.get("reason")}
    if intent.get("percent") is not None:
        kwargs["percent"] = str(intent["percent"])
    elif intent.get("final_total_cents") is not None:
        kwargs["final_total_cents"] = int(intent["final_total_cents"])
    else:
        kwargs["discount_cents"] = int(intent["discount_cents"])

    try:
        result = payments.adjust_order(
            conn,
            order["id"],
            actor_ref="atendente:whatsapp",
            **kwargs,
        )
    except Exception as error:  # noqa: BLE001
        return {
            "order_id": order["id"],
            "number": order["number"],
            "error": str(error)[:200],
        }

    updated = result["order"]
    reason = intent.get("reason")
    detail = f"Total era {cents_to_brl(previous_total)}."
    if intent.get("percent") is not None:
        detail += f" Desconto de {intent['percent']}%"
    elif intent.get("final_total_cents") is not None:
        detail += f" Valor final {cents_to_brl(int(updated['total_cents']))}"
    else:
        detail += f" Desconto de {cents_to_brl(int(updated['discount_cents']))}"
    if reason:
        detail += f" ({reason})"
    detail += f". Novo total: {cents_to_brl(int(updated['total_cents']))}."

    add_alert(
        conn,
        kind="system",
        ref=f"discount:{order['id']}:{updated['total_cents']}:{updated['updated_at']}",
        title="Desconto aplicado",
        body=detail,
        payload={
            "order_id": order["id"],
            "order_number": order["number"],
            "previous_total_cents": previous_total,
            "total_cents": updated["total_cents"],
            "discount_cents": updated["discount_cents"],
            "reason": reason,
        },
    )
    return {
        "order_id": order["id"],
        "number": order["number"],
        "previous_total_cents": previous_total,
        "total_cents": updated["total_cents"],
        "discount_cents": updated["discount_cents"],
        "reason": reason,
        "charge_changed": result["charge_changed"],
        "charge_error": result["charge_error"],
    }
