"""Contratos MCP e filtro por política."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from ..payments.settings import declaration_available

ROOT = Path(__file__).resolve().parents[3]
CONTRACT = ROOT / "contracts" / "mcp" / "outbox.tools.json"


def load_tools() -> list[dict[str, Any]]:
    document = json.loads(CONTRACT.read_text(encoding="utf-8"))
    return list(document.get("tools") or [])


def agent_tools(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    tools = [tool for tool in load_tools() if tool.get("exposedToAgent") is True]
    if not declaration_available(conn):
        tools = [tool for tool in tools if tool.get("availableWhen") != "admin_declaration"]
    return tools


def find_agent_tool(conn: sqlite3.Connection, name: str) -> dict[str, Any] | None:
    for tool in agent_tools(conn):
        if tool["name"] == name:
            return tool
    return None
