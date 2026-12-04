from __future__ import annotations

from pathlib import Path

from anota_core.agent import chat as agent_chat
from anota_core.agent.tools import build_tools, execute_tool
from anota_core.ai.settings import AISettings
from anota_core.db import migrate, open_db


def _db(tmp_path: Path):
    conn = open_db(tmp_path / "agent.sqlite")
    migrate(conn)
    return conn


def _state() -> dict:
    return {
        "store": {"name": "Cantina Teste"},
        "demo": True,
        "metrics": {"today_orders": 2, "unanswered": 1, "receivable": 1},
        "pipeline": [{"status": "in_production", "label": "Em preparo", "count": 1}],
        "orders": [{
            "id": "o1", "number": 10, "customer": "Ana", "channel": "whatsapp",
            "status": "in_production", "payment_status": "confirmed",
            "total_cents": 4200, "created_at": 1, "address_pending": False,
            "items": [{"name": "Pizza"}],
        }],
        "themes": [{"slug": "pedido", "label": "Pedidos", "unanswered": 1}],
        "outbox": [{"id": "m1", "theme": "pedido", "customer": "Ana",
                    "status": "queued", "body": "Boa noite"}],
        "catalog": [{"name": "Pizzas", "items": [{"name": "Marguerita", "price_cents": 4200, "active": 1}]}],
        "ai": {"configured": True, "model": "deepseek-chat"},
        "payments": {"policy": {"mode": "manual"}},
        "kitchen": {"tolerance_minutes": 25},
        "auto_reply": {"enabled": False, "mode": "heuristic"},
    }


def test_tools_e_estado(tmp_path):
    conn = _db(tmp_path)
    tools, nomes = build_tools(conn)
    nomes_reais = set(nomes.values())
    assert "app.state" in nomes_reais
    assert "orders.list" in nomes_reais
    assert any(name.startswith("outbox.") for name in nomes_reais)
    estado = execute_tool(conn, "app.state", {}, _state())
    assert estado["loja"] == "Cantina Teste"
    assert estado["pedidos"][0]["numero"] == 10
    lista = execute_tool(conn, "orders.list", {"status": "in_production"}, _state())
    assert len(lista["itens"]) == 1
    catalogo = execute_tool(conn, "catalog.list", {"limite": 1}, _state())
    assert catalogo["itens"][0]["nome"] == "Marguerita"
    try:
        execute_tool(conn, "orders.transition", {"order_id": "o1", "to": "refunded"}, _state())
        assert False, "deveria recusar transicao de estorno"
    except ValueError:
        pass
    conn.close()


def test_chat_faz_tool_call_e_responde(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    cfg = AISettings(True, "deepseek", "deepseek-chat", "https://api.deepseek.com",
                     True, "fake", None, None)
    monkeypatch.setattr(agent_chat.ai_settings, "get", lambda _conn: cfg)
    monkeypatch.setattr(agent_chat.ai_settings, "get_key", lambda _conn: "fake-key")
    chamadas = []

    def fake_post(base_url, api_key, payload, timeout=45):
        chamadas.append(payload)
        if len(chamadas) == 1:
            return {"choices": [{"message": {
                "content": "",
                "tool_calls": [{"id": "c1", "type": "function",
                                "function": {"name": "app_state", "arguments": "{}"}}],
            }}]}
        return {"choices": [{"message": {"content": "Há 1 pedido em preparo."}}]}

    monkeypatch.setattr(agent_chat.deepseek, "_post", fake_post)
    out = agent_chat.ask(conn, [{"role": "user", "content": "como está a cozinha?"}],
                         context={"view": "cozinha"}, state=_state())
    assert out["ok"] is True
    assert "1 pedido" in out["texto"]
    assert "app.state" in out["ferramentas"]
    assert chamadas[1]["messages"][-1]["role"] == "tool"
    conn.close()
