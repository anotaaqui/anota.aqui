"""Resposta automática do WhatsApp, sob responsabilidade do usuário.

O envio só acontece quando o toggle está ligado. A mensagem nova é classificada
antes: pedido, saudação, pagamento, dúvida, reclamação ou agradecimento. Fornecedor
e contatos marcados como "outro" nunca recebem resposta automática.
"""

from __future__ import annotations

import re
import sqlite3
import threading
import time
import unicodedata
import zlib
from typing import Any

from ..ai import deepseek as ai_deepseek
from ..ai import settings as ai_settings
from ..catalog.context import menu_context
from ..customers import payment_methods
from ..db import open_db
from ..kitchen import settings as kitchen_settings
from ..money import cents_to_brl
from ..orders.address import address_for_order, request_message
from ..orders.timing import delivery_estimate
from ..outbox import repo as outbox
from ..payments.settings import snapshot as payment_snapshot
from ..paths import resolve_db_path
from . import composer, contacts, flow
from . import settings as auto_settings

GREETING_RE = re.compile(
    r"^(bom dia|boa tarde|boa noite|oi+|ola|opa|e ai|eai|salve)\b"
)
ORDER_WORDS = (
    "pedido",
    "pedir",
    "quero",
    "gostaria",
    "marmita",
    "prato",
    "comida",
    "lanche",
    "bebida",
    "coca",
    "suco",
    "cardapio",
    "menu",
    "preco",
    "valor",
    "quanto",
    "porcao",
    "combo",
    "sobremesa",
    "tem ",
)
PAYMENT_WORDS = (
    "pix",
    "pagamento",
    "paguei",
    "chave",
    "comprovante",
    "transfer",
    "cartao",
    "dinheiro",
    "entregador",
)
COMPLAINT_WORDS = (
    "reclama",
    "ruim",
    "errado",
    "frio",
    "fria",
    "atras",
    "demor",
    "faltou",
    "veio",
)
THANKS_WORDS = ("obrigad", "valeu", "agradec")
QUESTION_WORDS = (
    "como",
    "qual",
    "quando",
    "onde",
    "quanto",
    "tem ",
    "o que",
    "voces tem",
    "voce tem",
)
CONSULT_WORDS = (
    "suger",
    "sugest",
    "indica",
    "recomenda",
    "sem carne",
    "sem proteina",
    "vegetarian",
    "vegan",
    "crianca",
    "alerg",
    "intoler",
    "adaptar",
    "remover a proteina",
    "tirar a proteina",
    "tirar a carne",
    "sem gluten",
    "opcoes",
    "opcao",
    "alternativa",
    "escada",
    "elevador",
    "andar",
    "apto",
    "apartamento",
    "bloco",
    "portao",
    "subir",
    "descer",
    "referencia",
    "ponto de referencia",
    "rua",
    "avenida",
    "estrada",
    "numero",
    "bairro",
    "cidade",
    "cep",
)
CANCEL_WORDS = (
    "cancela",
    "cancelar",
    "desisti",
    "nao quero mais o pedido",
    "nao quero esse pedido",
)
SPAM_WORDS = (
    "clique abaixo",
    "clique aqui",
    "mensagem automatica",
    "resposta automatica",
    "atendimento automatico",
    "escolha um dos botoes",
    "selecione uma opcao",
    "digite uma opcao",
    "assistente virtual",
    "nao consegui entender",
    "atualizar seu plano",
    "seu plano",
    "internet movel",
    "preco fixo",
    "oferta especial",
    "promocao",
    "imperdivel",
    "nao perca",
)

STATUS_LABELS = {
    "draft": "em rascunho",
    "quoted": "orçado",
    "awaiting_payment": "aguardando pagamento",
    "paid_confirmed": "na fila da cozinha",
    "dispatched": "na fila da cozinha",
    "in_production": "em preparo",
    "ready": "pronto",
    "out_for_delivery": "saiu para entrega",
    "delivered": "entregue",
    "picked_up": "retirado",
}


def _now() -> int:
    return int(time.time() * 1000)


def _normalize(text: str) -> str:
    value = " ".join(str(text or "").strip().lower().split())
    return (
        unicodedata.normalize("NFKD", value)
        .encode("ascii", "ignore")
        .decode()
    )


def _is_spam(text: str) -> bool:
    value = _normalize(text)
    return any(word in value for word in SPAM_WORDS)


def _is_consultation(text: str) -> bool:
    value = _normalize(text)
    return any(word in value for word in CONSULT_WORDS)


DELIVERY_QUESTION_WORDS = (
    "endereco",
    "referencia",
    "subir",
    "andar",
    "apto",
    "elevador",
    "escada",
    "portao",
    "bloco",
)


def _awaiting_delivery_details(conn: sqlite3.Connection, thread_id: str) -> bool:
    customer = conn.execute(
        "SELECT customer_id FROM whatsapp_threads WHERE id = ?", (thread_id,)
    ).fetchone()
    if customer is None:
        return False
    order = conn.execute(
        """SELECT id FROM orders
           WHERE customer_id = ?
             AND status NOT IN ('delivered','picked_up','canceled','refunded')
           ORDER BY created_at DESC LIMIT 1""",
        (customer["customer_id"],),
    ).fetchone()
    if order is None:
        return False
    last = conn.execute(
        """SELECT body FROM whatsapp_messages
           WHERE thread_id = ? AND direction = 'out'
           ORDER BY COALESCE(sent_at, created_at) DESC, created_at DESC LIMIT 1""",
        (thread_id,),
    ).fetchone()
    value = _normalize(last["body"] if last is not None else "")
    return any(word in value for word in DELIVERY_QUESTION_WORDS)


def _restriction(text: str) -> str:
    value = _normalize(text)
    if any(
        word in value
        for word in (
            "sem carne",
            "nao come carne",
            "vegetarian",
            "vegan",
            "sem proteina",
        )
    ):
        return "sem_carne"
    return ""


def _mentions_meat(body: str) -> bool:
    value = _normalize(body)
    return any(word in value for word in MEAT_WORDS)


def _asking_price(text: str) -> bool:
    value = _normalize(text)
    return any(
        word in value
        for word in ("quanto", "preco", "valor", "fica", "sai por", "custa")
    )


def _conversation_flags(
    conn: sqlite3.Connection, thread_id: str, text: str
) -> tuple[str, bool]:
    """Restrição e criança valem também para as mensagens seguintes da conversa."""
    value = _normalize(text)
    restriction = _restriction(text)
    children = "crianca" in value
    if restriction and children:
        return restriction, children
    rows = conn.execute(
        """SELECT body, created_at FROM whatsapp_messages
           WHERE thread_id = ? AND direction = 'in'
           ORDER BY created_at DESC LIMIT 6""",
        (thread_id,),
    ).fetchall()
    cutoff = _now() - 30 * 60_000
    for row in rows:
        if int(row["created_at"] or 0) < cutoff:
            break
        body = str(row["body"] or "")
        if not restriction and _restriction(body):
            restriction = "sem_carne"
        if not children and "crianca" in _normalize(body):
            children = True
        if restriction and children:
            break
    return restriction, children


def classify(text: str) -> dict[str, Any]:
    value = _normalize(text)
    if not value:
        return {"kind": "other", "should_reply": False, "text": value}
    has_order = any(word in value for word in ORDER_WORDS)
    has_payment = any(word in value for word in PAYMENT_WORDS)
    has_complaint = any(word in value for word in COMPLAINT_WORDS)
    has_thanks = any(word in value for word in THANKS_WORDS)
    has_question = (
        "?" in value
        or any(word in value for word in QUESTION_WORDS)
        or _is_consultation(value)
    )
    has_cancel = any(word in value for word in CANCEL_WORDS)

    if has_cancel:
        kind = "cancellation"
    elif GREETING_RE.match(value) and len(value) <= 48 and not (has_order or has_payment):
        kind = "greeting"
    elif has_payment:
        kind = "payment"
    elif has_complaint:
        kind = "complaint"
    elif has_order:
        kind = "order"
    elif has_thanks:
        kind = "thanks"
    elif has_question:
        kind = "question"
    else:
        kind = "other"
    return {
        "kind": kind,
        "should_reply": kind != "other",
        "text": value,
    }


def _customer(conn: sqlite3.Connection, thread_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT c.id, c.name, c.phone_e164 AS phone
           FROM whatsapp_threads t JOIN customers c ON c.id = t.customer_id
           WHERE t.id = ?""",
        (thread_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def _open_order(conn: sqlite3.Connection, customer_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT id, number, status, total_cents, subtotal_cents, delivery_fee_cents,
                  payment_method, payment_status, discount_cents, address_id,
                  address_pending, fulfillment
           FROM orders
           WHERE customer_id = ? AND status NOT IN ('delivered','picked_up','canceled','refunded')
           ORDER BY created_at DESC LIMIT 1""",
        (customer_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def _menu_text(conn: sqlite3.Connection) -> str:
    menu = menu_context(conn)
    lines = ["*Cardápio*"]
    count = 0
    for category in menu[:3]:
        lines.append(f"*{category['category']}*")
        for item in category["items"][:6]:
            lines.append(f"• {item['name']} — {cents_to_brl(item['price_cents'])}")
            count += 1
            if count >= 6:
                break
        if count >= 6:
            break
    if count == 0:
        return "Estou sem itens ativos no cardápio agora."
    lines.append("Me diga o que você quer pedir.")
    return "\n".join(lines)


MEAT_WORDS = (
    "frango",
    "carne",
    "file",
    "peixe",
    "figado",
    "bacon",
    "linguica",
    "presunto",
    "costela",
    "porco",
    "camarao",
    "parmegiana",
    "milanesa",
    "hamburguer",
    "salsicha",
    "atum",
    "salmao",
    "tilapia",
    "frutos do mar",
)


def _suggestion_text(conn: sqlite3.Connection) -> str:
    menu = menu_context(conn)
    picks: list[str] = []
    for category in menu:
        if "bebida" in str(category.get("category") or "").lower():
            continue
        for item in category.get("items", []):
            name = str(item.get("name") or "")
            if any(word in _normalize(name) for word in MEAT_WORDS):
                continue
            picks.append(f"• {name} — {cents_to_brl(item['price_cents'])}")
            if len(picks) >= 4:
                break
        if len(picks) >= 4:
            break
    lines = ["Posso montar uma opção leve com o que temos no cardápio:"]
    lines.extend(picks)
    lines.append(
        "Também dá para servir um prato sem a proteína, mantendo os acompanhamentos."
    )
    lines.append("A cozinha confirma a adaptação. Quer que eu monte uma dessas opções?")
    return "\n".join(lines)


def _payment_text(conn: sqlite3.Connection, customer_id: str) -> str:
    order = _open_order(conn, customer_id)
    payment = payment_snapshot(conn)
    if order is None:
        return "Me diga o valor ou o item que você quer pagar."
    if order["status"] in ("delivered", "picked_up", "canceled", "refunded"):
        return "O pagamento deste pedido já foi finalizado."
    total = cents_to_brl(int(order["total_cents"]))
    address_note = (
        "" if order.get("address_id") else f"\n{request_message(conn)}"
    )
    if order["payment_method"] in ("cash", "card"):
        method = "dinheiro ou cartão" if order["payment_method"] == "cash" else "cartão"
        return (
            f"Seu pedido está em {total}. O pagamento é na entrega, em {method}. "
            f"Seu pedido já está com a cozinha.{address_note}"
        )
    key = payment.get("pix_key") or ""
    if payment.get("mode") == "mercadopago" and key:
        return (
            f"Seu pedido está em {total}.\n*Pix:* {key}\n"
            "A confirmação é automática; eu te aviso assim que o pagamento cair."
        )
    return f"Seu pedido está em {total}.\n*Pix:* {key}\nPode enviar o comprovante."


def heuristic_reply(
    conn: sqlite3.Connection,
    customer: dict[str, Any],
    text: str,
    kind: str,
) -> str:
    name = str(customer.get("name") or "").split()[0] or "tudo bem"
    order = _open_order(conn, customer["id"])
    if kind == "greeting":
        return f"Olá, {name}! O que você quer pedir hoje?"
    if kind == "payment":
        return _payment_text(conn, customer["id"])
    if kind == "cancellation":
        return flow.RETENTION_MESSAGE
    if kind == "complaint":
        return "Sinto muito por isso. Vou verificar seu pedido e já te respondo."
    if kind == "thanks":
        return "De nada! Se precisar de algo, me chama."
    if kind in ("order", "question") and order is not None:
        status = STATUS_LABELS.get(order["status"], order["status"])
        if order["status"] in ("delivered", "picked_up", "canceled", "refunded"):
            return f"Seu pedido está {status}. Se precisar de algo, me chama."
        total = cents_to_brl(int(order["total_cents"]))
        address_note = (
            "" if order.get("address_id") else f" {request_message(conn)}"
        )
        if kind == "question":
            timing = delivery_estimate(conn, order["id"])
            forecast = f" {timing['label']}" if timing else " Já está quase saindo."
            return f"Seu pedido está {status}. Total: {total}.{forecast}{address_note}"
        return (
            f"Anotei seu pedido. Total: {total}. "
            f"Como prefere pagar: Pix ou ao entregador?{address_note}"
        )
    if kind in ("order", "question"):
        if _is_consultation(text):
            return _suggestion_text(conn)
        return _menu_text(conn)
    return "Recebi sua mensagem. Me diga como posso ajudar com o pedido."


def _order_context(conn: sqlite3.Connection, customer_id: str) -> dict[str, Any] | None:
    order = _open_order(conn, customer_id)
    if order is None:
        return None
    items = conn.execute(
        """SELECT name_snapshot, qty, unit_price_cents, notes
           FROM order_items WHERE order_id = ? ORDER BY created_at""",
        (order["id"],),
    ).fetchall()
    timing = delivery_estimate(conn, order["id"])
    return {
        "status": order["status"],
        "tempo_estimado_minutos": timing["estimate_minutes"] if timing else None,
        "tempo_decorrido_minutos": timing["elapsed_minutes"] if timing else None,
        "tempo_restante_minutos": timing["remaining_minutes"] if timing else None,
        "previsao_entrega": timing["label"] if timing else None,
        "itens": [
            {
                "nome": item["name_snapshot"],
                "qtd": item["qty"],
                "preco": cents_to_brl(item["unit_price_cents"]),
                "observacao": item["notes"],
            }
            for item in items
        ],
        "total": cents_to_brl(order["total_cents"]),
        "subtotal": cents_to_brl(order["subtotal_cents"]),
        "taxa_entrega": (
            cents_to_brl(order["delivery_fee_cents"])
            if order.get("delivery_fee_cents")
            else None
        ),
        "desconto": cents_to_brl(order["discount_cents"]),
        "desconto_aplicado": (
            cents_to_brl(order["discount_cents"])
            if order["discount_cents"]
            else None
        ),
        "endereco": address_for_order(conn, order["id"]),
        "entrega_pendente": bool(order.get("address_pending")),
        "fulfillment": order.get("fulfillment"),
        "forma_pagamento": order["payment_method"],
        "pagamento": order["payment_status"],
    }


def _ensure_order_question(body: str, kind: str) -> str:
    text = (body or "").strip()
    if not text or kind != "order":
        return text
    if "?" in text:
        return text
    lowered = text.lower()
    if "pedir" in lowered or "pedido" in lowered:
        return text
    return f"{text}\nO que você quer pedir?"


METHOD_LABELS = {
    "pix_static": "Pix",
    "cash": "dinheiro",
    "card": "cartão",
    "stripe": "cartão",
}
REOPEN_OPENERS = (
    "Oi, {name}! Que bom te ver de novo.",
    "Olá, {name}! Bom te ver por aqui outra vez.",
    "Oi, {name}! Que bom que você voltou.",
)
REOPEN_WISHES = (
    "Espero que desta vez você aproveite nossa deliciosa comida.",
    "Tomara que hoje você curta bastante nossa comida.",
    "Desta vez quero te ver aproveitando bem nossa comida.",
)


def _order_items(conn: sqlite3.Connection, order_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT name_snapshot, qty FROM order_items
           WHERE order_id = ? ORDER BY created_at""",
        (order_id,),
    ).fetchall()
    return [{"nome": row["name_snapshot"], "qtd": row["qty"]} for row in rows]


def _customer_context(conn: sqlite3.Connection, customer_id: str) -> dict[str, Any]:
    rows = conn.execute(
        """SELECT id, status, payment_method, created_at FROM orders
           WHERE customer_id = ? ORDER BY created_at DESC LIMIT 8""",
        (customer_id,),
    ).fetchall()
    latest = rows[0] if rows else None
    cancelled = latest if latest and latest["status"] in ("canceled", "refunded") else None
    methods = payment_methods.methods_for_customer(conn, customer_id)
    return {
        "pedidos_anteriores": len(rows),
        "ultimo_pedido": (
            {
                "status": latest["status"],
                "itens": _order_items(conn, latest["id"]),
            }
            if latest
            else None
        ),
        "ultimo_pedido_cancelado": (
            {"itens": _order_items(conn, cancelled["id"])} if cancelled else None
        ),
        "formas_pagamento": [
            {
                "forma": METHOD_LABELS.get(row["method"], row["method"]),
                "usos": row["times_used"],
            }
            for row in methods[:3]
        ],
    }


def _reopening_reply(conn: sqlite3.Connection, customer: dict[str, Any]) -> str:
    name = str(customer.get("name") or "").split()[0] or "tudo bem"
    context = _customer_context(conn, customer["id"])
    cancelled = context.get("ultimo_pedido_cancelado") or {}
    items = cancelled.get("itens") or []
    seed = zlib.crc32(
        f"{customer.get('id') or ''}:{time.strftime('%Y%m%d')}".encode()
    )
    opener = REOPEN_OPENERS[seed % len(REOPEN_OPENERS)].format(name=name)
    wish = REOPEN_WISHES[(seed // 7) % len(REOPEN_WISHES)]
    parts = [opener, wish]
    if items:
        item = str(items[0].get("nome") or "").strip()
        if item:
            parts.append(f"A {item} continua no cardápio.")
    parts.append("O que você quer pedir hoje?")
    return " ".join(parts)


def _llm_reply(
    conn: sqlite3.Connection,
    thread_id: str,
    customer: dict[str, Any],
    *,
    reopening: bool = False,
    restriction: str = "",
    for_children: bool = False,
    asking_price: bool = False,
) -> str | None:
    if not ai_settings.ready(conn):
        return None
    settings = ai_settings.get(conn)
    key = ai_settings.get_key(conn)
    rows = conn.execute(
        """SELECT direction, body FROM whatsapp_messages
           WHERE thread_id = ?
           ORDER BY COALESCE(sent_at, created_at) DESC, created_at DESC
           LIMIT 12""",
        (thread_id,),
    ).fetchall()
    payment = payment_snapshot(conn)
    order = _order_context(conn, customer["id"])
    result = ai_deepseek.suggest_reply(
        settings,
        key,
        contact_name=customer.get("name") or "",
        messages=[dict(row) for row in reversed(rows)],
        menu=menu_context(conn),
        payment_mode=payment["mode"],
        pix_key=payment["pix_key"],
        order=order,
        request_reference=kitchen_settings.get_request_reference(conn),
        request_access=kitchen_settings.get_request_access(conn),
        customer_context=_customer_context(conn, customer["id"]),
        reopening=reopening,
        restriction=restriction,
        for_children=for_children,
        asking_price=asking_price,
    )
    if not result.get("should_reply"):
        return None
    if result.get("contact_kind") in ("supplier", "other"):
        return None
    body = str(result.get("body") or "").strip()
    if order is None and any(
        token in body.lower() for token in ("endereço", "endereco", "anotei seu endereço")
    ):
        return None
    return body or None


def generate(
    conn: sqlite3.Connection,
    thread_id: str,
    text: str,
    *,
    mode: str,
    reopening: bool = False,
) -> tuple[str | None, str]:
    customer = _customer(conn, thread_id)
    if customer is None:
        return None, "other"
    if _is_spam(text):
        return None, "other"
    kind = classify(text)["kind"]
    restriction, for_children = _conversation_flags(conn, thread_id, text)
    asking_price = _asking_price(text)
    if (
        kind == "other"
        and len(text.split()) <= 6
        and _awaiting_delivery_details(conn, thread_id)
    ):
        kind = "question"
    if kind == "other":
        return None, kind
    if kind == "cancellation":
        return heuristic_reply(conn, customer, text, kind), kind
    if mode == "llm" and (kind != "greeting" or reopening):
        try:
            body = _llm_reply(
                conn,
                thread_id,
                customer,
                reopening=reopening,
                restriction=restriction,
                for_children=for_children,
            )
        except Exception:  # noqa: BLE001
            body = None
        if body:
            if restriction == "sem_carne" and _mentions_meat(body):
                return _suggestion_text(conn), kind
            return _ensure_order_question(body, kind), kind
    if kind == "greeting" and reopening:
        return _reopening_reply(conn, customer), kind
    return heuristic_reply(conn, customer, text, kind), kind


def _process(
    conn: sqlite3.Connection,
    thread_id: str,
    message_id: str,
    text: str,
    *,
    mode: str | None = None,
) -> dict[str, Any] | None:
    selected = mode if mode in auto_settings.MODES else auto_settings.mode(conn)
    customer = _customer(conn, thread_id)
    if customer is None:
        return None
    if contacts.get_kind(conn, customer["id"]) in ("supplier", "other"):
        return None
    kind = classify(text)["kind"]
    flow_state = flow.state(conn, thread_id)
    reopening = False
    if flow_state == "closed":
        if kind != "greeting":
            return None
        flow.clear(conn, thread_id)
        flow_state = "normal"
        reopening = True
    try:
        conn.execute(
            """INSERT INTO auto_reply_log
                 (message_id, thread_id, mode, kind, body, status, error, created_at, sent_at)
               VALUES (?, ?, ?, NULL, NULL, 'queued', NULL, ?, NULL)""",
            (message_id, thread_id, selected, _now()),
        )
    except sqlite3.IntegrityError:
        row = conn.execute(
            "SELECT status FROM auto_reply_log WHERE message_id = ?", (message_id,)
        ).fetchone()
        if row is None or row["status"] not in ("skipped", "error"):
            return None
        conn.execute(
            """UPDATE auto_reply_log
               SET mode = ?, kind = NULL, body = NULL, status = 'queued',
                   error = NULL, created_at = ?, sent_at = NULL
               WHERE message_id = ?""",
            (selected, _now(), message_id),
        )

    reply = None
    if flow_state == "retention" and kind != "cancellation":
        decision = flow.classify_retention(text)
        if decision == "reject":
            flow.close(conn, thread_id)
            kind = "retention_closed"
            reply = flow.CLOSED_MESSAGE
        else:
            flow.clear(conn, thread_id)
            if decision == "accept" and kind == "other":
                kind = "retention_accept"
                reply = (
                    "Claro! Me diga o que você quer pedir ou o que quer ajustar no pedido."
                )
    if reply is None:
        reply, kind = generate(
            conn, thread_id, text, mode=selected, reopening=reopening
        )
    if not reply:
        conn.execute(
            "UPDATE auto_reply_log SET kind = ?, status = 'skipped' WHERE message_id = ?",
            (kind, message_id),
        )
        return None
    try:
        result = composer.auto_reply_job(
            reply,
            phone=customer.get("phone"),
            expected_name=customer.get("name"),
        )
    except Exception as error:  # noqa: BLE001
        conn.execute(
            "UPDATE auto_reply_log SET kind = ?, body = ?, status = 'error', error = ? WHERE message_id = ?",
            (kind, reply, str(error)[:300], message_id),
        )
        return None
    now = _now()
    conn.execute(
        """UPDATE auto_reply_log
           SET kind = ?, body = ?, status = 'sent', sent_at = ?
           WHERE message_id = ?""",
        (kind, reply, now, message_id),
    )
    print(
        f"[auto] resposta enviada para {customer.get('name') or 'cliente'}: {kind}",
        flush=True,
    )
    return {"kind": kind, "body": reply, "sent": bool(result.get("sent"))}


STATUS_KEYS = (
    "paid",
    "address_request",
    "address_confirmed",
    "in_production",
    "ready",
    "out_for_delivery",
    "delivered",
    "canceled",
    "refunded",
    "correction",
)
_IN_FLIGHT: set[str] = set()
_IN_FLIGHT_LOCK = threading.Lock()
STATUS_MESSAGE_KEYS = (
    "paid",
    "in_production",
    "ready",
    "out_for_delivery",
    "delivered",
)
STATUS_MESSAGE_LABELS = {
    "paid": "pagamento confirmado",
    "in_production": "em preparo",
    "ready": "pronto",
    "out_for_delivery": "saiu para entrega",
    "delivered": "entregue",
}


def _status_body(
    conn: sqlite3.Connection, item: sqlite3.Row, customer_name: str
) -> str:
    if not ai_settings.ready(conn):
        return str(item["body"])
    order = conn.execute(
        """SELECT id, total_cents, payment_method, fulfillment
           FROM orders WHERE id = ?""",
        (item["order_id"],),
    ).fetchone()
    if order is None:
        return str(item["body"])
    items = [
        row["name_snapshot"]
        for row in conn.execute(
            "SELECT name_snapshot FROM order_items WHERE order_id = ? ORDER BY created_at",
            (item["order_id"],),
        )
    ]
    timing = delivery_estimate(conn, item["order_id"])
    return ai_deepseek.suggest_status_message(
        ai_settings.get(conn),
        ai_settings.get_key(conn),
        customer_name=customer_name,
        status=STATUS_MESSAGE_LABELS.get(item["event_key"], item["event_key"]),
        items=items,
        remaining_minutes=(
            float(timing["remaining_minutes"]) if timing else None
        ),
        total=cents_to_brl(int(order["total_cents"] or 0)),
        payment_method=str(order["payment_method"] or ""),
        fulfillment=str(order["fulfillment"] or ""),
    )


def _update_worker(db_path: str, item_id: str) -> None:
    conn = None
    try:
        conn = open_db(db_path)
        if not auto_settings.enabled(conn):
            return
        item = conn.execute(
            "SELECT * FROM outbox_items WHERE id = ?", (item_id,)
        ).fetchone()
        if item is None or item["status"] != "queued":
            return
        if item["event_key"] not in STATUS_KEYS:
            return
        customer = conn.execute(
            """SELECT name, phone_e164 FROM customers WHERE id = ?""",
            (item["customer_id"],),
        ).fetchone()
        if customer is None or not customer["phone_e164"]:
            outbox.mark_blocked(
                conn, item_id, "auto: cliente sem telefone", actor="system"
            )
            return
        if not composer.is_ready():
            return
        body = str(item["body"])
        if item["event_key"] in STATUS_MESSAGE_KEYS:
            try:
                body = _status_body(conn, item, customer["name"])
            except Exception:  # noqa: BLE001
                body = str(item["body"])
        try:
            composer.update_job(
                body,
                phone=customer["phone_e164"],
                expected_name=customer["name"],
            )
        except Exception as error:  # noqa: BLE001
            message = str(error).lower()
            if "offline" in message or "tempo esgotado" in message:
                return
            outbox.mark_blocked(
                conn, item_id, f"auto: {str(error)[:200]}", actor="system"
            )
            return
        outbox.mark_inserting(conn, item_id, actor="system")
        outbox.mark_inserted(conn, item_id, actor="system")
        outbox.mark_sent(conn, item_id, evidence="observed", actor="system")
        print(
            f"[auto] aviso enviado para {customer['name']}: {item['event_key']}",
            flush=True,
        )
    except Exception as error:  # noqa: BLE001
        print(f"[auto] aviso: {str(error)[:160]}", flush=True)
    finally:
        with _IN_FLIGHT_LOCK:
            _IN_FLIGHT.discard(item_id)
        if conn is not None:
            conn.close()


def flush_pending_updates(
    conn: sqlite3.Connection, db_path: str | None = None
) -> int:
    if not auto_settings.enabled(conn):
        return 0
    target = str(db_path or resolve_db_path())
    placeholders = ",".join("?" for _ in STATUS_KEYS)
    rows = conn.execute(
        f"""SELECT id FROM outbox_items
            WHERE status = 'queued' AND order_id IS NOT NULL
              AND event_key IN ({placeholders})
            ORDER BY created_at LIMIT 5""",
        STATUS_KEYS,
    ).fetchall()
    started = 0
    for row in rows:
        item_id = row["id"]
        with _IN_FLIGHT_LOCK:
            if item_id in _IN_FLIGHT:
                continue
            _IN_FLIGHT.add(item_id)
        started += 1
        threading.Thread(
            target=_update_worker,
            args=(target, item_id),
            daemon=True,
            name="auto-update",
        ).start()
    return started


def update_loop(db_path: str | None = None) -> None:
    target = str(db_path or resolve_db_path())
    while True:
        conn = None
        try:
            conn = open_db(target)
            flush_pending_updates(conn, target)
        except Exception:  # noqa: BLE001
            pass
        finally:
            if conn is not None:
                conn.close()
        time.sleep(5)


SUPERVISOR_STALE_QUEUE_MS = 90_000
SUPERVISOR_SKIPPED_MS = 15 * 60_000
SUPERVISOR_ERROR_MS = 20_000
SUPERVISOR_WINDOW_MS = 24 * 60 * 60_000
_SUPERVISOR_IN_FLIGHT: set[str] = set()
_SUPERVISOR_LOCK = threading.Lock()


def claim_unanswered(
    conn: sqlite3.Connection, *, now: int | None = None, limit: int = 3
) -> list[dict[str, Any]]:
    """Mensagens do cliente que ficaram sem resposta e podem ser retomadas."""
    if not auto_settings.enabled(conn):
        return []
    now = now or _now()
    rows = conn.execute(
        """SELECT m.id, m.thread_id, m.customer_id, m.body,
                  COALESCE(m.sent_at, m.created_at) AS message_at,
                  l.status AS log_status, l.created_at AS log_created
           FROM whatsapp_messages m
           LEFT JOIN auto_reply_log l ON l.message_id = m.id
           WHERE m.direction = 'in'
             AND m.id = (
               SELECT m2.id FROM whatsapp_messages m2
               WHERE m2.thread_id = m.thread_id AND m2.direction = 'in'
               ORDER BY COALESCE(m2.sent_at, m2.created_at) DESC,
                        m2.created_at DESC, m2.id DESC
               LIMIT 1
             )
             AND COALESCE(m.sent_at, m.created_at) >= ?
           ORDER BY COALESCE(m.sent_at, m.created_at) DESC
           LIMIT 8""",
        (now - SUPERVISOR_WINDOW_MS,),
    ).fetchall()

    claimed: list[dict[str, Any]] = []
    for row in rows:
        text = str(row["body"] or "").strip()
        if not text or _is_spam(text):
            continue
        if contacts.get_kind(conn, row["customer_id"]) in ("supplier", "other"):
            continue
        state = flow.state(conn, row["thread_id"])
        if state == "closed" and classify(text)["kind"] != "greeting":
            continue
        status = str(row["log_status"] or "")
        age = now - int(row["log_created"] or 0)
        if status == "sent":
            continue
        if status == "queued" and age < SUPERVISOR_STALE_QUEUE_MS:
            continue
        if status == "skipped" and age < SUPERVISOR_SKIPPED_MS:
            continue
        if status == "error" and age < SUPERVISOR_ERROR_MS:
            continue
        if status == "queued":
            conn.execute(
                """UPDATE auto_reply_log
                   SET status = 'error', error = 'supervisor: sem resposta'
                   WHERE message_id = ?""",
                (row["id"],),
            )
        claimed.append(
            {
                "id": row["id"],
                "thread_id": row["thread_id"],
                "body": text,
                "log_status": status or "missing",
            }
        )
        if len(claimed) >= limit:
            break
    return claimed


def _supervise_worker(db_path: str, item: dict[str, Any]) -> None:
    conn = None
    try:
        conn = open_db(db_path)
        if not auto_settings.enabled(conn):
            return
        if not composer.is_ready():
            return
        print(
            f"[auto] supervisor retomando conversa ({item['log_status']})",
            flush=True,
        )
        _process(conn, item["thread_id"], item["id"], item["body"])
    except Exception as error:  # noqa: BLE001
        print(f"[auto] supervisor: {str(error)[:160]}", flush=True)
    finally:
        with _SUPERVISOR_LOCK:
            _SUPERVISOR_IN_FLIGHT.discard(item["id"])
        if conn is not None:
            conn.close()


def supervise_loop(db_path: str | None = None) -> None:
    target = str(db_path or resolve_db_path())
    while True:
        conn = None
        try:
            conn = open_db(target)
            for item in claim_unanswered(conn):
                with _SUPERVISOR_LOCK:
                    if item["id"] in _SUPERVISOR_IN_FLIGHT:
                        continue
                    _SUPERVISOR_IN_FLIGHT.add(item["id"])
                threading.Thread(
                    target=_supervise_worker,
                    args=(target, item),
                    daemon=True,
                    name="auto-supervisor",
                ).start()
        except Exception as error:  # noqa: BLE001
            print(f"[auto] supervisor: {str(error)[:160]}", flush=True)
        finally:
            if conn is not None:
                conn.close()
        time.sleep(4)


def _worker(db_path: str, thread_id: str, message_id: str, text: str) -> None:
    conn = None
    try:
        conn = open_db(db_path)
        if not auto_settings.enabled(conn):
            return
        _process(conn, thread_id, message_id, text)
    except Exception as error:  # noqa: BLE001
        print(f"[auto] erro: {str(error)[:160]}", flush=True)
    finally:
        if conn is not None:
            conn.close()


def schedule(
    db_path: str | None,
    thread_id: str,
    messages: list[dict[str, Any]] | None,
) -> None:
    """Agenda uma resposta para a última mensagem nova recebida do cliente."""
    inbound = [
        message
        for message in (messages or [])
        if message.get("direction") != "out" and message.get("id") and message.get("body")
    ]
    if not inbound:
        return
    message = inbound[-1]
    thread = threading.Thread(
        target=_worker,
        args=(
            str(db_path or resolve_db_path()),
            thread_id,
            str(message["id"]),
            str(message["body"]),
        ),
        daemon=True,
        name="auto-reply",
    )
    thread.start()
