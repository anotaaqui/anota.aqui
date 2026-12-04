"""Ferramentas do agente do anota.aqui.

O agente só enxerga o que está aqui: estado operacional e ações seguras do app.
Não há shell, navegador, arquivos ou internet arbitrária. As ações de operador
(envio de WhatsApp, cobrança, estorno, confirmação de pagamento) continuam fora.
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Callable

from ..mcp.contracts import agent_tools
from ..mcp.server import HANDLERS
from ..orders.repo import get_order, transition_order

ALLOWED_TRANSITIONS = {
    "dispatched", "in_production", "ready", "out_for_delivery",
    "delivered", "picked_up",
}


def _schema(properties: dict | None = None, required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "properties": properties or {},
        "required": required or [],
    }


EXTRA_TOOLS: list[dict[str, Any]] = [
    {
        "name": "app.state",
        "description": "Resumo operacional do app: pedidos, cozinha, mensagens, temas, catálogo e métricas.",
        "inputSchema": _schema(),
    },
    {
        "name": "orders.list",
        "description": "Lista pedidos, opcionalmente por status (ex.: in_production, out_for_delivery, awaiting_payment).",
        "inputSchema": _schema({
            "status": {"type": "string", "description": "Status exato do pedido."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
        }),
    },
    {
        "name": "orders.get",
        "description": "Detalhe de um pedido por id (uuid).",
        "inputSchema": _schema({"order_id": {"type": "string"}}, ["order_id"]),
    },
    {
        "name": "orders.transition",
        "description": "Avança o status de um pedido. Use só quando o operador pedir claramente. Não cancela, não estorna e não confirma pagamento.",
        "inputSchema": _schema({
            "order_id": {"type": "string"},
            "to": {
                "type": "string",
                "enum": sorted(ALLOWED_TRANSITIONS),
            },
        }, ["order_id", "to"]),
    },
    {
        "name": "catalog.list",
        "description": "Lista o cardápio com categorias, itens, preço e disponibilidade.",
        "inputSchema": _schema({
            "limite": {"type": "integer", "minimum": 1, "maximum": 200},
        }),
    },
    {
        "name": "settings.get",
        "description": "Configurações operacionais seguras: cozinha, atendimento, IA configurada e pagamento. Nunca devolve chaves.",
        "inputSchema": _schema(),
    },
]


# --------------------------------------------------------------- compact state
def _num(value: Any) -> int:
    try:
        return int(value or 0)
    except Exception:
        return 0


def compact_state(state: dict | None) -> dict:
    if not isinstance(state, dict):
        return {}
    orders = state.get("orders") or []
    compact_orders = []
    for order in orders[:60]:
        compact_orders.append({
            "id": order.get("id"),
            "numero": order.get("number"),
            "cliente": order.get("customer"),
            "canal": order.get("channel"),
            "status": order.get("status"),
            "pagamento": order.get("payment_status"),
            "total_centavos": _num(order.get("total_cents")),
            "itens": len(order.get("items") or []),
            "criado_em": order.get("created_at"),
            "endereco_pendente": bool(order.get("address_pending")),
            "a_receber": bool(order.get("receivable")),
        })
    outbox = state.get("outbox") or []
    messages = []
    for item in outbox[:20]:
        messages.append({
            "id": item.get("id"),
            "tema": item.get("theme"),
            "cliente": item.get("customer"),
            "status": item.get("status"),
            "texto": str(item.get("body") or "")[:280],
            "pedido": item.get("order_number"),
            "criado_em": item.get("created_at"),
        })
    themes = [{
        "slug": theme.get("slug"),
        "nome": theme.get("label") or theme.get("name"),
        "nao_respondidas": _num(theme.get("unanswered")),
        "sla_min": theme.get("sla_minutes"),
    } for theme in (state.get("themes") or [])]
    catalog = state.get("catalog") or []
    catalog_count = sum(len(category.get("items") or []) for category in catalog)
    ai = state.get("ai") or {}
    return {
        "loja": (state.get("store") or {}).get("name"),
        "demo": bool(state.get("demo")),
        "metricas": state.get("metrics") or {},
        "fluxo": state.get("pipeline") or [],
        "cozinha": state.get("kitchen") or {},
        "pedidos": compact_orders,
        "mensagens": {
            "nao_respondidas": (state.get("metrics") or {}).get("unanswered"),
            "temas": themes,
            "recentes": messages,
        },
        "whatsapp": (state.get("whatsapp") or {}).get("stats") or {},
        "catalogo": {"categorias": len(catalog), "itens": catalog_count},
        "ia": {
            "configurada": bool(ai.get("configured")),
            "modelo": ai.get("model"),
        },
        "pagamento": {
            "modo": ((state.get("payments") or {}).get("policy") or {}).get("mode"),
            "mp_configurado": bool((state.get("mp") or {}).get("configured")),
        },
        "atendimento": state.get("auto_reply") or {},
    }


# --------------------------------------------------------------- tools
def _state_tool(conn, args, state):  # noqa: ANN001
    return compact_state(state)


def _orders_list(conn, args, state):  # noqa: ANN001
    status = str(args.get("status") or "").strip()
    try:
        limit = max(1, min(50, int(args.get("limit") or 20)))
    except Exception:
        limit = 20
    orders = compact_state(state).get("pedidos") or []
    if status:
        orders = [order for order in orders if order.get("status") == status]
    return {"status": status or "todos", "itens": orders[:limit]}


def _orders_get(conn, args, state):  # noqa: ANN001
    order_id = str(args.get("order_id") or "").strip()
    if not order_id:
        raise ValueError("order_id obrigatório")
    order = get_order(conn, order_id)
    if not order:
        raise ValueError("pedido não encontrado")
    return {
        "id": order.get("id"),
        "numero": order.get("number"),
        "cliente": order.get("customer"),
        "status": order.get("status"),
        "pagamento": order.get("payment_status"),
        "total_centavos": _num(order.get("total_cents")),
        "itens": order.get("items") or [],
        "endereco": order.get("address") or {},
        "eventos": order.get("events") or [],
    }


def _orders_transition(conn, args, state):  # noqa: ANN001
    order_id = str(args.get("order_id") or "").strip()
    target = str(args.get("to") or "").strip()
    if not order_id:
        raise ValueError("order_id obrigatório")
    if target not in ALLOWED_TRANSITIONS:
        raise ValueError("transição não permitida pelo agente")
    order = transition_order(
        conn, order_id, target, actor="agent", actor_ref="agent-chat"
    )
    return {
        "id": order.get("id"),
        "numero": order.get("number"),
        "status": order.get("status"),
        "pagamento": order.get("payment_status"),
    }


def _catalog_list(conn, args, state):  # noqa: ANN001
    try:
        limit = max(1, min(200, int(args.get("limite") or 80)))
    except Exception:
        limit = 80
    saida = []
    for category in state.get("catalog") or []:
        for item in category.get("items") or []:
            saida.append({
                "categoria": category.get("name"),
                "nome": item.get("name"),
                "preco_centavos": _num(item.get("price_cents")),
                "ativo": bool(item.get("active")),
                "estacao": item.get("station"),
            })
            if len(saida) >= limit:
                return {"itens": saida}
    return {"itens": saida}


def _settings_get(conn, args, state):  # noqa: ANN001
    return {
        "cozinha": state.get("kitchen") or {},
        "atendimento": state.get("auto_reply") or {},
        "ia": compact_state(state).get("ia") or {},
        "pagamento": compact_state(state).get("pagamento") or {},
        "loja": (state.get("store") or {}).get("name"),
    }


EXTRA_HANDLERS: dict[str, Callable] = {
    "app.state": _state_tool,
    "orders.list": _orders_list,
    "orders.get": _orders_get,
    "orders.transition": _orders_transition,
    "catalog.list": _catalog_list,
    "settings.get": _settings_get,
}


def _safe_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name)[:64]


def build_tools(conn: sqlite3.Connection) -> tuple[list[dict], dict[str, str]]:
    """Monta o schema OpenAI e o mapa nome-seguro -> nome-real."""
    tools: list[dict] = []
    nomes: dict[str, str] = {}
    for tool in EXTRA_TOOLS:
        safe = _safe_name(tool["name"])
        nomes[safe] = tool["name"]
        tools.append({
            "type": "function",
            "function": {
                "name": safe,
                "description": tool["description"],
                "parameters": tool["inputSchema"],
            },
        })
    for tool in agent_tools(conn):
        name = str(tool.get("name") or "")
        if name not in HANDLERS:
            continue
        safe = _safe_name(name)
        nomes[safe] = name
        tools.append({
            "type": "function",
            "function": {
                "name": safe,
                "description": str(tool.get("description") or "")[:500],
                "parameters": tool.get("inputSchema") or _schema(),
            },
        })
    return tools, nomes


def execute_tool(conn: sqlite3.Connection, name: str, args: dict, state: dict) -> Any:
    """Executa uma ferramenta permitida e devolve JSON-serializável."""
    if name in EXTRA_HANDLERS:
        return EXTRA_HANDLERS[name](conn, args or {}, state or {})
    if name in HANDLERS:
        return HANDLERS[name](conn, args or {})
    raise ValueError(f"ferramenta não permitida: {name}")
