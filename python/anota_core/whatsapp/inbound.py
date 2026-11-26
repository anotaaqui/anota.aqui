"""Leitura e triagem de mensagens do WhatsApp Web."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import unicodedata
from datetime import datetime
from typing import Any

from ..ids import uuid7
from . import contacts

MAX_BODY = 4000
MAX_BATCH = 80

KIND_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("complaint", ("faltou", "errado", "frio", "atrasou", "demorou", "reclama", "problema", "cancelar", "ruim")),
    ("payment", ("pix", "paguei", "pagamento", "comprovante", "transferi", "enviei o pix", "recebi")),
    ("order", ("quero", "pedido", "pedir", "combo", "marmita", "prato", "bebida", "cardapio", "menu", "entrega", "retirada", "porcao")),
    ("question", ("horario", "abre", "fecha", "endereco", "onde", "qual", "quanto", "tem ", "aceita", "taxa", "delivery", "como")),
    ("greeting", ("oi", "ola", "bom dia", "boa tarde", "boa noite", "tudo bem")),
]

NEGATIVE = ("faltou", "errado", "frio", "atrasou", "demorou", "problema", "ruim", "reclama", "cancelar", "nunca")
POSITIVE = ("obrigado", "obrigada", "valeu", "otimo", "excelente", "adorei", "gostei", "perfeito", "delicia")

KIND_LABELS = {
    "order": "Pedido",
    "payment": "Pagamento",
    "question": "Dúvida",
    "complaint": "Reclamação",
    "greeting": "Saudação",
    "other": "Outro",
}


def _now() -> int:
    return int(time.time() * 1000)


def normalize(text: str | None) -> str:
    value = unicodedata.normalize("NFKD", text or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", value.lower()).strip()


def classify(body: str, direction: str = "in") -> dict[str, Any]:
    text = normalize(body)
    kind = "other"
    confidence = 0.0
    for candidate, words in KIND_RULES:
        matches = sum(1 for word in words if word in text)
        if matches:
            kind = candidate
            confidence = min(0.95, 0.45 + 0.15 * matches)
            break

    sentiment = "neutral"
    if any(word in text for word in NEGATIVE):
        sentiment = "negative"
    elif any(word in text for word in POSITIVE):
        sentiment = "positive"

    summary = re.sub(r"\s+", " ", body).strip()
    if len(summary) > 140:
        summary = summary[:137].rstrip() + "..."
    needs_attention = kind == "complaint" or (kind == "payment" and direction == "in") or sentiment == "negative"

    return {
        "kind": kind,
        "confidence": round(confidence, 2),
        "sentiment": sentiment,
        "summary": summary,
        "needs_attention": 1 if needs_attention else 0,
    }


def _digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def _parse_sent_at(value: Any, time_text: str | None = None, date_text: str | None = None) -> int | None:
    """Converte o horário recebido em epoch ms.

    Só aceita data completa. Horário sem data é ambíguo (pode ser de ontem) e
    vira `None`; o ingest grava NULL em vez de inventar "agora".
    """
    if isinstance(value, (int, float)) and value > 10**11:
        return int(value)
    if isinstance(value, str) and value.isdigit() and len(value) >= 13:
        return int(value)
    if time_text and date_text:
        try:
            parsed = datetime.strptime(f"{date_text} {time_text}", "%d/%m/%Y %H:%M")
            return int(parsed.timestamp() * 1000)
        except ValueError:
            return None
    return None


def _ensure_customer_thread(conn: sqlite3.Connection, contact: dict[str, Any]) -> tuple[sqlite3.Row, sqlite3.Row]:
    name = (contact.get("name") or "").strip() or "Contato WhatsApp"
    digits = _digits(contact.get("phone"))
    now = _now()

    if len(digits) >= 10:
        phone = f"+{digits}"
    else:
        phone = "web:" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:12]

    customer = conn.execute(
        "SELECT * FROM customers WHERE phone_e164 = ?", (phone,)
    ).fetchone()

    # O telefone pode aparecer depois que a conversa já foi lida. Nesse caso,
    # adota o contato temporário do mesmo nome em vez de duplicar o histórico.
    if customer is None and len(digits) >= 10:
        proxy = "web:" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:12]
        temporary = conn.execute(
            "SELECT * FROM customers WHERE phone_e164 = ?", (proxy,)
        ).fetchone()
        if temporary is not None:
            conn.execute(
                "UPDATE customers SET phone_e164 = ?, updated_at = ? WHERE id = ?",
                (phone, now, temporary["id"]),
            )
            conn.execute(
                "UPDATE whatsapp_threads SET phone_e164 = ?, updated_at = ? WHERE customer_id = ?",
                (phone, now, temporary["id"]),
            )
            customer = conn.execute(
                "SELECT * FROM customers WHERE id = ?", (temporary["id"],)
            ).fetchone()

    if customer is None:
        customer_id = uuid7(now)
        conn.execute(
            """INSERT INTO customers (id, name, phone_e164, marketing_opt_in, created_at, updated_at)
               VALUES (?, ?, ?, 0, ?, ?)""",
            (customer_id, name, phone, now, now),
        )
        customer = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    elif not customer["name"] or customer["name"] == "Contato WhatsApp":
        conn.execute("UPDATE customers SET name = ?, updated_at = ? WHERE id = ?", (name, now, customer["id"]))
        customer = conn.execute("SELECT * FROM customers WHERE id = ?", (customer["id"],)).fetchone()

    thread = conn.execute(
        "SELECT * FROM whatsapp_threads WHERE customer_id = ?", (customer["id"],)
    ).fetchone()
    if thread is None:
        thread_id = uuid7(now)
        conn.execute(
            """INSERT INTO whatsapp_threads
               (id, customer_id, phone_e164, last_inbound_at, last_outbound_at, last_seen_at, created_at, updated_at)
               VALUES (?, ?, ?, NULL, NULL, ?, ?, ?)""",
            (thread_id, customer["id"], phone, now, now, now),
        )
        thread = conn.execute("SELECT * FROM whatsapp_threads WHERE id = ?", (thread_id,)).fetchone()
    return customer, thread


def ingest(conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
    contact = payload.get("contact") or {}
    messages = payload.get("messages") or []
    if not isinstance(messages, list) or not messages:
        return {"stored": 0, "skipped": 0, "thread": None}

    customer, thread = _ensure_customer_thread(conn, contact)
    stored = 0
    skipped = 0
    now = _now()
    queue_llm = False
    try:
        from ..ai.settings import ready as ai_ready

        queue_llm = ai_ready(conn)
    except Exception:  # noqa: BLE001
        queue_llm = False
    llm_status = "pending" if queue_llm else "none"

    for index, raw in enumerate(messages[:MAX_BATCH]):
        if not isinstance(raw, dict):
            skipped += 1
            continue
        body = str(raw.get("body") or "").strip()[:MAX_BODY]
        if not body:
            skipped += 1
            continue
        direction = "out" if raw.get("direction") == "out" else "in"
        wa_id = str(raw.get("wa_id") or "").strip() or None
        if wa_id is None:
            wa_id = "hash:" + hashlib.sha256(
                f"{thread['id']}|{direction}|{body}|{raw.get('sent_at') or ''}".encode("utf-8")
            ).hexdigest()[:24]

        sent_at = _parse_sent_at(raw.get("sent_at"), raw.get("time"), raw.get("date"))
        existing = conn.execute(
            "SELECT id, sent_at FROM whatsapp_messages WHERE wa_message_id = ?", (wa_id,)
        ).fetchone()
        if existing:
            if sent_at and existing["sent_at"] != sent_at:
                conn.execute(
                    "UPDATE whatsapp_messages SET sent_at = ? WHERE id = ?",
                    (sent_at, existing["id"]),
                )
            skipped += 1
            continue

        analysis = classify(body, direction)
        stamp = now + index
        conn.execute(
            """INSERT INTO whatsapp_messages
               (id, thread_id, customer_id, wa_message_id, direction, author, body,
                kind, sentiment, summary, needs_attention, confidence, source, raw_json,
                sent_at, created_at, llm_status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                uuid7(now),
                thread["id"],
                customer["id"],
                wa_id,
                direction,
                str(raw.get("author") or "").strip()[:120] or None,
                body,
                analysis["kind"],
                analysis["sentiment"],
                analysis["summary"],
                analysis["needs_attention"],
                analysis["confidence"],
                "whatsapp-web",
                json.dumps(raw, ensure_ascii=False)[:4000],
                sent_at,
                stamp,
                llm_status,
            ),
        )
        stored += 1
        if direction == "in":
            conn.execute(
                "UPDATE whatsapp_threads SET last_inbound_at = MAX(COALESCE(last_inbound_at, 0), ?), last_seen_at = ?, updated_at = ? WHERE id = ?",
                (sent_at, sent_at, now, thread["id"]),
            )
        else:
            conn.execute(
                "UPDATE whatsapp_threads SET last_outbound_at = MAX(COALESCE(last_outbound_at, 0), ?), last_seen_at = ?, updated_at = ? WHERE id = ?",
                (sent_at, sent_at, now, thread["id"]),
            )

    return {
        "stored": stored,
        "skipped": skipped,
        "thread": {
            "id": thread["id"],
            "customer": customer["name"],
            "phone": customer["phone_e164"],
        },
    }


def overview(conn: sqlite3.Connection, *, limit: int = 40) -> dict[str, Any]:
    rows = [
        dict(row)
        for row in conn.execute(
            """SELECT m.*, c.name AS customer_name, c.phone_e164 AS phone, t.id AS thread_id
               FROM whatsapp_messages m
               JOIN whatsapp_threads t ON t.id = m.thread_id
               JOIN customers c ON c.id = m.customer_id
               ORDER BY COALESCE(m.sent_at, m.created_at) DESC, m.created_at DESC, m.id DESC
               LIMIT 300"""
        )
    ]
    rows.sort(
        key=lambda item: (
            item.get("sent_at") or item.get("created_at") or 0,
            item.get("created_at") or 0,
            item["id"],
        )
    )

    threads: dict[str, dict[str, Any]] = {}
    for message in rows:
        thread = threads.setdefault(
            message["thread_id"],
            {
                "id": message["thread_id"],
                "customer_id": message["customer_id"],
                "customer": message["customer_name"],
                "phone": message["phone"],
                "kind": contacts.get_kind(conn, message["customer_id"]),
                "count": 0,
                "attention": 0,
                "last_at": None,
                "last_body": None,
                "last_kind": None,
                "messages": [],
            },
        )
        thread["count"] += 1
        thread["attention"] += 1 if message["needs_attention"] and message["direction"] == "in" else 0
        if message.get("sent_at"):
            thread["last_at"] = message["sent_at"]
        thread["sort_at"] = message.get("sent_at") or message.get("created_at")
        thread["last_body"] = message["summary"] or message["body"]
        thread["last_kind"] = message["kind"]
        thread["messages"].append(
            {
                "id": message["id"],
                "direction": message["direction"],
                "author": message["author"],
                "body": message["body"],
                "kind": message["kind"],
                "kind_label": KIND_LABELS.get(message["kind"], message["kind"]),
                "sentiment": message["sentiment"],
                "summary": message["summary"],
                "needs_attention": bool(message["needs_attention"]),
                "confidence": message["confidence"],
                "classifier": message.get("classifier") or "rules",
                "llm_status": message.get("llm_status") or "none",
                "llm_summary": message.get("llm_summary"),
                "sent_at": message.get("sent_at"),
            }
        )

    ordered = sorted(threads.values(), key=lambda item: item.get("sort_at") or 0, reverse=True)[:limit]
    for thread in ordered:
        thread["messages"] = thread["messages"][-60:]

    by_kind: dict[str, int] = {}
    for message in rows:
        if message["direction"] == "in":
            by_kind[message["kind"]] = by_kind.get(message["kind"], 0) + 1

    return {
        "threads": ordered,
        "stats": {
            "messages": len(rows),
            "inbound": sum(1 for message in rows if message["direction"] == "in"),
            "attention": sum(
                1 for message in rows if message["needs_attention"] and message["direction"] == "in"
            ),
            "by_kind": by_kind,
        },
    }
