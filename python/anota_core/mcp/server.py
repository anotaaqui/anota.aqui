"""Servidor MCP sobre stdio (JSON-RPC por linha)."""

from __future__ import annotations

import json
import sqlite3
import sys
from typing import Any, Callable

from ..db import migrate, open_db
from ..outbox import repo as outbox
from ..paths import ensure_parent, resolve_db_path
from ..payments import service as payments
from ..payments.settings import PaymentPolicyError
from ..version import PRODUCT_NAME, PRODUCT_VERSION
from .contracts import agent_tools, find_agent_tool

SUPPORTED_PROTOCOLS = {"2024-11-05", "2025-03-26", "2025-06-18"}
DEFAULT_PROTOCOL = "2024-11-05"

Handler = Callable[[sqlite3.Connection, dict[str, Any]], Any]


def _customers_ensure(conn: sqlite3.Connection, args: dict[str, Any]) -> dict[str, Any]:
    customer = outbox.ensure_customer(
        conn, str(args.get("phone_e164", "")), args.get("name")
    )
    return {"customer_id": customer["id"], "phone_e164": customer["phone_e164"]}


def _outbox_enqueue(conn: sqlite3.Connection, args: dict[str, Any]) -> dict[str, Any]:
    item = outbox.enqueue(
        conn,
        theme=str(args.get("theme", "")),
        customer_id=str(args.get("customer_id", "")),
        body=str(args.get("body", "")),
        order_id=args.get("order_id"),
        priority=int(args.get("priority", 50)),
        run_id=args.get("run_id"),
        actor="agent",
    )
    return {"item_id": item["id"], "status": item["status"]}


def _outbox_list(conn: sqlite3.Connection, args: dict[str, Any]) -> dict[str, Any]:
    theme = args.get("theme")
    status = args.get("status")
    customer_id = args.get("customer_id")
    limit = max(1, min(int(args.get("limit", 50)), 200))

    items = outbox.list_by_status(conn, status, theme) if status else outbox.list_unanswered(conn, theme)
    if customer_id:
        items = [item for item in items if item["customer_id"] == customer_id]
    return {
        "items": [
            {
                "id": item["id"],
                "theme": item["theme"],
                "customer_id": item["customer_id"],
                "order_id": item["order_id"],
                "status": item["status"],
                "priority": item["priority"],
                "body": item["body"],
                "blocked_reason": item["blocked_reason"],
                "created_at": item["created_at"],
                "inserted_at": item["inserted_at"],
                "sent_at": item["sent_at"],
            }
            for item in items[:limit]
        ]
    }


def _outbox_edit(conn: sqlite3.Connection, args: dict[str, Any]) -> dict[str, Any]:
    item = outbox.edit_body(conn, str(args.get("item_id", "")), str(args.get("body", "")), actor="agent")
    return {"item_id": item["id"], "status": item["status"]}


def _outbox_cancel(conn: sqlite3.Connection, args: dict[str, Any]) -> dict[str, Any]:
    item = outbox.cancel_item(
        conn, str(args.get("item_id", "")), str(args.get("reason", "cancelado")), actor="agent"
    )
    return {"item_id": item["id"], "status": item["status"]}


def _themes_list(conn: sqlite3.Connection, _args: dict[str, Any]) -> dict[str, Any]:
    rows = conn.execute(
        """SELECT t.slug, t.name, t.sla_minutes, t.insert_allowed,
                  SUM(CASE WHEN i.status IN ('queued','blocked') THEN 1 ELSE 0 END) AS unanswered
           FROM themes t
           LEFT JOIN outbox_items i ON i.theme_id = t.id
           GROUP BY t.id ORDER BY t.priority"""
    ).fetchall()
    return {
        "themes": [
            {
                "slug": row["slug"],
                "name": row["name"],
                "sla_minutes": row["sla_minutes"],
                "insert_allowed": bool(row["insert_allowed"]),
                "unanswered": row["unanswered"],
            }
            for row in rows
        ]
    }


def _payments_status(conn: sqlite3.Connection, args: dict[str, Any]) -> dict[str, Any]:
    return payments.get_status(conn, str(args.get("order_id", "")))


def _payments_declare(conn: sqlite3.Connection, args: dict[str, Any]) -> dict[str, Any]:
    order = payments.declare_paid(
        conn,
        str(args.get("order_id", "")),
        declared_by=str(args.get("declared_by", "")),
        declaration=str(args.get("declaration", "")),
        run_id=args.get("run_id"),
    )
    return {
        "order_id": order["id"],
        "status": order["status"],
        "payment_status": order["payment_status"],
    }


HANDLERS: dict[str, Handler] = {
    "customers.ensure": _customers_ensure,
    "outbox.enqueue": _outbox_enqueue,
    "outbox.list": _outbox_list,
    "outbox.edit": _outbox_edit,
    "outbox.cancel": _outbox_cancel,
    "themes.list": _themes_list,
    "payments.status": _payments_status,
    "payments.declare_paid": _payments_declare,
}


def _ok(request_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def handle_request(conn: sqlite3.Connection, request: dict[str, Any]) -> dict[str, Any] | None:
    request_id = request.get("id")
    method = request.get("method")
    params = request.get("params") or {}

    if method == "initialize":
        requested = params.get("protocolVersion")
        protocol = requested if requested in SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL
        return _ok(
            request_id,
            {
                "protocolVersion": protocol,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": f"{PRODUCT_NAME} core", "version": PRODUCT_VERSION},
            },
        )

    if method == "notifications/initialized":
        return None

    if method == "ping":
        return _ok(request_id, {})

    if method == "tools/list":
        tools = [
            {"name": tool["name"], "description": tool["description"], "inputSchema": tool["inputSchema"]}
            for tool in agent_tools(conn)
            if tool["name"] in HANDLERS
        ]
        return _ok(request_id, {"tools": tools})

    if method == "tools/call":
        name = str(params.get("name", ""))
        arguments = params.get("arguments") or {}
        tool = find_agent_tool(conn, name)
        if tool is None or name not in HANDLERS:
            return _error(request_id, -32602, f"tool desconhecida ou restrita: {name}")
        try:
            data = HANDLERS[name](conn, arguments)
            return _ok(
                request_id,
                {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, default=str)}], "isError": False},
            )
        except (PaymentPolicyError, ValueError, outbox.OutboxError) as error:
            return _ok(request_id, {"content": [{"type": "text", "text": str(error)}], "isError": True})
        except Exception as error:  # noqa: BLE001
            return _ok(request_id, {"content": [{"type": "text", "text": f"{type(error).__name__}: {error}"}], "isError": True})

    return _error(request_id, -32601, f"método não suportado: {method}")


def run_stdio(conn: sqlite3.Connection) -> None:
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            print(json.dumps(_error(None, -32700, "JSON inválido")), flush=True)
            continue
        response = handle_request(conn, request)
        if response is not None:
            print(json.dumps(response, ensure_ascii=False, default=str), flush=True)


def main() -> int:
    path = resolve_db_path()
    ensure_parent(path)
    conn = open_db(path)
    migrate(conn)
    try:
        run_stdio(conn)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
