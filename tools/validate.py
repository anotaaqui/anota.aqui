#!/usr/bin/env python3
"""Valida os artefatos normativos do repositório.

- aplica as migrações SQLite em um banco temporário e confere o resultado
- valida os contratos JSON (estrutura + meta-schema, quando jsonschema existir)

Uso: python tools/validate.py
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = ROOT / "core" / "schema"
CONTRACT_DIR = ROOT / "contracts" / "mcp"

EXPECTED_THEMES = {"pedido", "pagamento", "producao", "entrega", "suporte", "posvenda"}

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"FAIL  {msg}")


def ok(msg: str) -> None:
    print(f"ok    {msg}")


def check_schema() -> None:
    files = sorted(SCHEMA_DIR.glob("*.sql"))
    if not files:
        fail("nenhuma migração encontrada em core/schema")
        return

    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "check.sqlite"
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            for path in files:
                conn.executescript(path.read_text(encoding="utf-8"))
            ok(f"{len(files)} migração(ões) aplicada(s)")

            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            required = {
                "orders",
                "order_items",
                "order_events",
                "outbox_items",
                "outbox_events",
                "themes",
                "print_jobs",
                "customers",
                "payments",
                "agent_runs",
            }
            missing = required - tables
            if missing:
                fail(f"tabelas ausentes: {sorted(missing)}")
            else:
                ok(f"{len(tables)} tabelas criadas")

            themes = {row[0] for row in conn.execute("SELECT slug FROM themes")}
            if themes != EXPECTED_THEMES:
                fail(f"temas divergentes: {sorted(themes)}")
            else:
                ok("6 temas semeados")

            fk = list(conn.execute("PRAGMA foreign_key_check"))
            if fk:
                fail(f"violações de FK: {fk[:3]}")
            else:
                ok("integridade referencial")

            version = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
            ok(f"schema_migrations = {version}")
        except sqlite3.Error as exc:
            fail(f"erro SQLite: {exc}")
        finally:
            conn.close()


def check_contracts() -> None:
    files = sorted(CONTRACT_DIR.glob("*.json"))
    if not files:
        fail("nenhum contrato em contracts/mcp")
        return

    try:
        import jsonschema  # type: ignore
    except ImportError:
        jsonschema = None

    for path in files:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            fail(f"{path.name}: JSON inválido ({exc})")
            continue

        tools = doc.get("tools")
        if not isinstance(tools, list) or not tools:
            fail(f"{path.name}: 'tools' ausente ou vazio")
            continue

        names: set[str] = set()
        for tool in tools:
            name = tool.get("name")
            if not name:
                fail(f"{path.name}: tool sem nome")
                continue
            if name in names:
                fail(f"{path.name}: tool duplicada {name}")
            names.add(name)

            schema = tool.get("inputSchema")
            if not isinstance(schema, dict):
                fail(f"{path.name}:{name}: inputSchema ausente")
                continue

            if name.startswith("whatsapp.") and name not in {
                "whatsapp.compose",
                "whatsapp.mark_sent",
                "whatsapp.observe_sent",
            }:
                fail(f"{path.name}:{name}: tool de WhatsApp não prevista no invariante")

            exposed = tool.get("exposedToAgent")
            if not isinstance(exposed, bool):
                fail(f"{path.name}:{name}: exposedToAgent ausente ou não booleano")
            elif exposed and name.startswith("whatsapp."):
                fail(f"{path.name}:{name}: ferramenta de operador exposta ao agente")

            available = tool.get("availableWhen")
            if available is not None:
                if available != "admin_declaration":
                    fail(f"{path.name}:{name}: availableWhen desconhecido: {available}")
                if name != "payments.declare_paid":
                    fail(f"{path.name}:{name}: availableWhen só é válido em payments.declare_paid")
                if exposed is not True:
                    fail(f"{path.name}:{name}: availableWhen exige exposedToAgent=true")

            if jsonschema:
                try:
                    jsonschema.Draft202012Validator.check_schema(schema)
                except Exception as exc:  # noqa: BLE001
                    fail(f"{path.name}:{name}: schema inválido ({exc})")

        # invariante: nenhuma tool com verbo de envio
        forbidden = {"send", "submit", "send_message", "mensagem.enviar"}
        leaked = [n for n in names if n.split(".")[-1] in forbidden]
        if leaked:
            fail(f"{path.name}: tools de envio proibidas: {leaked}")
        else:
            ok(f"{path.name}: {len(names)} tools, nenhuma de envio")


def main() -> int:
    print("== schema ==")
    check_schema()
    print("\n== contratos ==")
    check_contracts()

    print()
    if failures:
        print(f"{len(failures)} falha(s)")
        return 1
    print("tudo válido")
    return 0


if __name__ == "__main__":
    sys.exit(main())
