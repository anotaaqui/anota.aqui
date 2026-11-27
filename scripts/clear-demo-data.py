#!/usr/bin/env python3
"""Remove todos os dados simulados do banco do anota.aqui.

Apaga apenas dados transacionais e o cardápio de demonstração; preserva
configurações, chaves, OAuth, estações, impressoras e preferências. Antes de
limpar, grava uma cópia do banco em %LOCALAPPDATA%\\anota.aqui\\backups.

Uso:
    python scripts/clear-demo-data.py
    python scripts/clear-demo-data.py --db caminho/anota.sqlite
    python scripts/clear-demo-data.py --no-backup
"""

from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import time
from pathlib import Path

CLEAR_TABLES = (
    "agent_runs",
    "tool_calls",
    "change_log",
    "print_jobs",
    "outbox_events",
    "outbox_items",
    "payment_events",
    "payment_charges",
    "payments",
    "order_item_modifiers",
    "order_items",
    "order_events",
    "orders",
    "item_tags",
    "item_modifier_groups",
    "availability",
    "items",
    "categories",
    "auto_reply_log",
    "whatsapp_messages",
    "whatsapp_threads",
    "customer_payment_methods",
    "notifications",
    "expenses",
    "addresses",
    "customers",
    "mp_transactions",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--db",
        default=os.path.join(
            os.environ.get("LOCALAPPDATA", ""), "anota.aqui", "anota.sqlite"
        ),
    )
    parser.add_argument("--no-backup", action="store_true")
    args = parser.parse_args()

    path = Path(args.db)
    if not path.is_file():
        raise SystemExit(f"banco não encontrado: {path}")

    if not args.no_backup:
        backups = path.parent / "backups"
        backups.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = backups / f"anota-antes-de-limpar-{stamp}.sqlite"
        shutil.copy2(path, backup)
        print(f"cópia de segurança: {backup}")

    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        before = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        for table in CLEAR_TABLES:
            try:
                conn.execute(f"DELETE FROM {table}")
            except sqlite3.OperationalError:
                continue
        conn.execute("DELETE FROM settings WHERE key = 'store.name'")
        conn.commit()
        conn.execute("VACUUM")
        after = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    finally:
        conn.close()

    print(f"pedidos: {before} -> {after}")
    print("dados simulados removidos; configurações e chaves preservadas")
    print(f"banco: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
