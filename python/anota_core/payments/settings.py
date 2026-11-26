"""Política de confirmação de pagamento."""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from typing import Any

from ..secrets import protect, unprotect


class PaymentPolicyError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class PaymentPolicy:
    mode: str
    allow_admin_declaration: bool
    admin_ids: tuple[str, ...]
    mp_configured: bool
    mp_hint: str | None
    mp_sandbox: bool
    pix_modal: bool


def _now() -> int:
    return int(time.time() * 1000)


def get_policy(conn: sqlite3.Connection) -> PaymentPolicy:
    row = conn.execute("SELECT * FROM payment_settings WHERE id = 1").fetchone()
    if row is None:
        raise PaymentPolicyError("payment_settings ausente")
    admin_ids = tuple(json.loads(row["admin_ids_json"] or "[]"))
    return PaymentPolicy(
        mode=row["mode"],
        allow_admin_declaration=bool(row["allow_admin_declaration"]),
        admin_ids=admin_ids,
        mp_configured=bool(row["mp_access_token_ciphertext"]),
        mp_hint=row["mp_token_hint"],
        mp_sandbox=bool(row["mp_sandbox"]),
        pix_modal=bool(row["pix_modal"]),
    )


def declaration_available(conn: sqlite3.Connection) -> bool:
    policy = get_policy(conn)
    return policy.mode == "manual" and policy.allow_admin_declaration


def set_policy(
    conn: sqlite3.Connection,
    *,
    mode: str,
    allow_admin_declaration: bool | None = None,
    admin_ids: list[str] | None = None,
) -> PaymentPolicy:
    if mode not in ("manual", "mercadopago"):
        raise PaymentPolicyError(f"modo inválido: {mode}")

    current = get_policy(conn)
    allow = current.allow_admin_declaration if allow_admin_declaration is None else allow_admin_declaration
    admins = list(current.admin_ids if admin_ids is None else admin_ids)

    if mode == "mercadopago":
        # Regra dura: Mercado Pago desliga a declaração do administrador.
        allow = False

    if not admins or not all(isinstance(item, str) and item.strip() for item in admins):
        raise PaymentPolicyError("admin_ids precisa de ao menos um identificador")

    conn.execute(
        """UPDATE payment_settings
           SET mode = ?, allow_admin_declaration = ?, admin_ids_json = ?, updated_at = ?
           WHERE id = 1""",
        (mode, 1 if allow else 0, json.dumps(admins, ensure_ascii=False), _now()),
    )
    return get_policy(conn)


def configure_mercadopago(
    conn: sqlite3.Connection, *, access_token: str, sandbox: bool = False
) -> PaymentPolicy:
    token = (access_token or "").strip()
    if len(token) < 10:
        raise PaymentPolicyError("access token inválido")
    conn.execute(
        """UPDATE payment_settings
           SET mp_access_token_ciphertext = ?, mp_token_hint = ?, mp_sandbox = ?, updated_at = ?
           WHERE id = 1""",
        (protect(token), token[-4:], 1 if sandbox else 0, _now()),
    )
    return get_policy(conn)


def get_mercadopago_token(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT mp_access_token_ciphertext FROM payment_settings WHERE id = 1"
    ).fetchone()
    if row is None or not row["mp_access_token_ciphertext"]:
        raise PaymentPolicyError("Mercado Pago não configurado")
    return unprotect(row["mp_access_token_ciphertext"])


def set_pix_modal(conn: sqlite3.Connection, enabled: bool) -> PaymentPolicy:
    conn.execute(
        "UPDATE payment_settings SET pix_modal = ?, updated_at = ? WHERE id = 1",
        (1 if enabled else 0, _now()),
    )
    return get_policy(conn)


def is_admin(conn: sqlite3.Connection, declared_by: str) -> bool:
    policy = get_policy(conn)
    return declared_by.strip() in policy.admin_ids


def snapshot(conn: sqlite3.Connection) -> dict[str, Any]:
    policy = get_policy(conn)
    return {
        "mode": policy.mode,
        "allow_admin_declaration": policy.allow_admin_declaration,
        "admin_ids": list(policy.admin_ids),
        "mp_configured": policy.mp_configured,
        "mp_hint": policy.mp_hint,
        "mp_sandbox": policy.mp_sandbox,
        "pix_modal": policy.pix_modal,
        "pix_key": get_pix_key(conn),
        "manual_confirmation": get_manual_confirmation(conn),
        "auto_link_pix": get_auto_link_pix(conn),
    }


def get_pix_key(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = 'payment.pix_key'").fetchone()
    return str(row["value"]).strip() if row is not None else ""


def get_auto_link_pix(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'payment.auto_link_pix'"
    ).fetchone()
    return row is not None and str(row["value"]) == "1"


def set_auto_link_pix(conn: sqlite3.Connection, enabled: bool) -> bool:
    value = "1" if enabled else "0"
    conn.execute(
        """INSERT INTO settings (key, value, updated_at)
           VALUES ('payment.auto_link_pix', ?, ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (value, _now()),
    )
    return enabled


def get_manual_confirmation(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'payment.manual_confirmation'"
    ).fetchone()
    return row is None or str(row["value"]) != "0"


def set_manual_confirmation(conn: sqlite3.Connection, enabled: bool) -> bool:
    value = "1" if enabled else "0"
    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES ('payment.manual_confirmation', ?, ?)
           ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at""",
        (value, _now()),
    )
    return enabled


def manual_confirmation_available(conn: sqlite3.Connection) -> bool:
    policy = get_policy(conn)
    if policy.mode == "manual":
        return policy.allow_admin_declaration
    return get_manual_confirmation(conn)


def set_pix_key(conn: sqlite3.Connection, key: str) -> str:
    value = (key or "").strip()[:140]
    now = _now()
    if value:
        conn.execute(
            """INSERT INTO settings (key, value, updated_at) VALUES ('payment.pix_key', ?, ?)
               ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at""",
            (value, now),
        )
    else:
        conn.execute("DELETE FROM settings WHERE key = 'payment.pix_key'")
    return value
