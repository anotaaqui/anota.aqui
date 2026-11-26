"""Estado da conversa: pós-venda após cancelamento."""

from __future__ import annotations

import re
import sqlite3
import time
import unicodedata

PREFIX = "wa.flow:"
STATES = ("normal", "retention", "closed")
RETENTION_MESSAGE = (
    "Pedido cancelado. Antes de encerrar, posso te ajudar a ajustar o pedido "
    "ou trocar por outro item? Se preferir, responda 'não' para finalizar."
)
CLOSED_MESSAGE = "Tudo bem. Atendimento encerrado."
REJECT_WORDS = (
    "nao",
    "nao quero",
    "nao precisa",
    "deixa",
    "pode finalizar",
    "finaliza",
    "encerra",
    "so isso",
    "tchau",
    "obrigad",
)
ACCEPT_WORDS = (
    "sim",
    "quero",
    "pode",
    "ajuda",
    "trocar",
    "outro",
    "cardapio",
    "pedido",
    "ver",
)


def _now() -> int:
    return int(time.time() * 1000)


def _normalize(text: str) -> str:
    value = " ".join(str(text or "").strip().lower().split())
    return (
        unicodedata.normalize("NFKD", value)
        .encode("ascii", "ignore")
        .decode()
    )


def state(conn: sqlite3.Connection, thread_id: str) -> str:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = ?", (PREFIX + thread_id,)
    ).fetchone()
    value = str(row["value"]) if row is not None else "normal"
    return value if value in STATES else "normal"


def set_state(conn: sqlite3.Connection, thread_id: str, value: str) -> str:
    if value not in STATES:
        value = "normal"
    if value == "normal":
        conn.execute("DELETE FROM settings WHERE key = ?", (PREFIX + thread_id,))
        return value
    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (PREFIX + thread_id, value, _now()),
    )
    return value


def close(conn: sqlite3.Connection, thread_id: str) -> str:
    return set_state(conn, thread_id, "closed")


def start_retention(conn: sqlite3.Connection, thread_id: str) -> str:
    return set_state(conn, thread_id, "retention")


def clear(conn: sqlite3.Connection, thread_id: str) -> str:
    return set_state(conn, thread_id, "normal")


def classify_retention(text: str) -> str:
    value = _normalize(text)
    if not value:
        return "neutral"
    if re.search(r"\bnao\b", value):
        return "reject"
    if any(word in value for word in REJECT_WORDS):
        return "reject"
    if any(word in value for word in ACCEPT_WORDS):
        return "accept"
    return "neutral"
