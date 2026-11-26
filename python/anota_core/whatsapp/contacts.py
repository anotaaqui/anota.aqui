"""Tipo de contato do WhatsApp: cliente, fornecedor ou outro.

Fica na tabela `settings` para não exigir migração e sobrevive a reinícios.
Somente clientes recebem sugestão de resposta e detecção de pedido.
"""

from __future__ import annotations

import sqlite3
import time

KINDS = {"customer", "supplier", "other"}


class ContactKindError(ValueError):
    pass


def _key(customer_id: str) -> str:
    return f"wa.kind:{customer_id}"


def get_kind(conn: sqlite3.Connection, customer_id: str) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (_key(customer_id),)).fetchone()
    if row is None or row["value"] not in KINDS:
        return "unknown"
    return str(row["value"])


def set_kind(conn: sqlite3.Connection, customer_id: str, kind: str) -> str:
    if kind not in KINDS and kind != "unknown":
        raise ContactKindError("tipo de contato inválido")
    key = _key(customer_id)
    if kind == "unknown":
        conn.execute("DELETE FROM settings WHERE key = ?", (key,))
        return "unknown"
    now = int(time.time() * 1000)
    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at""",
        (key, kind, now),
    )
    return kind
