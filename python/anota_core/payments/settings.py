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
    }
