from __future__ import annotations

import json
from pathlib import Path

from anota_core.agent import chat as agent_chat
from anota_core.agent import opencode
from anota_core.ai.settings import AISettings
from anota_core.db import migrate, open_db


def _db(tmp_path: Path):
    conn = open_db(tmp_path / "opencode.sqlite")
    migrate(conn)
    return conn


def test_parse_texto_e_sessao():
    saida = "\n".join([
        json.dumps({"type": "step_start", "sessionID": "ses_1", "part": {}}),
        json.dumps({"type": "text", "sessionID": "ses_1",
                    "part": {"type": "text", "text": "Ola"}}),
        json.dumps({"type": "text", "sessionID": "ses_1",
                    "part": {"type": "text", "text": " mundo"}}),
    ])
    texto, sessao, erro = opencode._parse(saida)
    assert texto == "Ola\n mundo"
    assert sessao == "ses_1"
    assert erro is None


def test_parse_erro_limite_gratuito():
    saida = json.dumps({
        "type": "error",
        "error": {"type": "provider.free-limit", "message": "x",
                  "retryAfterMs": 3_600_000},
    })
    texto, _, erro = opencode._parse(saida)
    assert texto == ""
    assert erro["type"] == "provider.free-limit"
    assert "limite gratuito" in erro["message"].lower()
    assert opencode._renova(3_600_000)


def test_ask_sem_binario_pede_configuracao(monkeypatch):
    monkeypatch.setattr(opencode, "_binario", lambda: None)
    out = opencode.ask([{"role": "user", "content": "oi"}])
    assert out["ok"] is False
    assert out["configurar"] is True
    assert out["modo"] == "opencode"


def test_ask_le_jsonl_do_cli(monkeypatch):
    monkeypatch.setattr(opencode, "_binario", lambda: "opencode")
    monkeypatch.setattr(opencode, "_env", lambda: {})
    monkeypatch.setattr(opencode, "_diretorio", lambda: None)
    monkeypatch.setattr(opencode, "_uso", lambda: {"prompts": 1, "limite_esgotado": False,
                                                   "renova_em": None})

    class Proc:
        stdout = (json.dumps({"type": "text", "sessionID": "ses_9",
                              "part": {"type": "text", "text": "Tudo certo"}})
                  + "\n").encode()
        stderr = b""

    monkeypatch.setattr(opencode.subprocess, "run", lambda *a, **k: Proc())
    out = opencode.ask([{"role": "user", "content": "como está?"}], state={})
    assert out["ok"] is True
    assert out["texto"] == "Tudo certo"
    assert out["modo"] == "opencode"
    assert out["ferramentas"] == []


def test_chat_cai_no_opencode_sem_chave(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    cfg = AISettings(False, "deepseek", "deepseek-chat", "https://api.deepseek.com",
                     False, None, None, None)
    monkeypatch.setattr(agent_chat.ai_settings, "get", lambda _conn: cfg)
    monkeypatch.setattr(opencode, "available", lambda: True)
    monkeypatch.setattr(opencode, "ask", lambda *a, **k: {
        "ok": True, "texto": "resposta local", "modo": "opencode", "ferramentas": [],
    })
    out = agent_chat.ask(conn, [{"role": "user", "content": "oi"}], state={})
    assert out["ok"] is True
    assert out["texto"] == "resposta local"
    assert out["modo"] == "opencode"
    conn.close()


def test_chat_sem_ia_nenhuma(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    cfg = AISettings(False, "deepseek", "deepseek-chat", "https://api.deepseek.com",
                     False, None, None, None)
    monkeypatch.setattr(agent_chat.ai_settings, "get", lambda _conn: cfg)
    monkeypatch.setattr(opencode, "available", lambda: False)
    out = agent_chat.ask(conn, [{"role": "user", "content": "oi"}], state={})
    assert out["ok"] is False
    assert out["configurar"] is True
    conn.close()
