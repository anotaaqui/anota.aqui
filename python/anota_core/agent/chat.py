"""Loop de conversa do agente do console.

O agente usa o DeepSeek já configurado no app e só pode chamar as ferramentas
de ``agent.tools``. Não há shell, navegador, arquivos ou internet arbitrária;
envio de WhatsApp, cobrança, estorno e confirmação de pagamento continuam
humanos.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..ai import deepseek, settings as ai_settings
from .tools import build_tools, compact_state, execute_tool

MAX_HISTORY = 18
MAX_TOOL_ROUNDS = 5
MAX_TOOL_RESULT = 12_000


def _system_prompt(context: dict | None, state: dict | None) -> str:
    context = context or {}
    resumo = compact_state(state)
    tela = str(context.get("view") or "mensagens")
    pedido = str(context.get("selected") or "").strip()
    linhas = [
        "Voce e o agente operacional do anota.aqui, um console local de restaurante.",
        "Fale portugues do Brasil, de forma curta, direta e util para quem esta no turno.",
        "Use as ferramentas para consultar o app. Nunca invente pedido, valor, mensagem ou pagamento.",
        "Voce pode ler todo o estado e preparar/editar itens da caixa de saida.",
        "Voce NAO envia WhatsApp, NAO cobra, NAO estorna e NAO confirma pagamento:",
        "essas acoes sao humanas. Se pedirem, explique e ofereca o proximo passo seguro.",
        "Antes de mudar o status de um pedido, diga em uma frase o que vai fazer.",
        "Se faltar dado, pergunte ou consulte app.state. Nao use conhecimento externo.",
        f"Tela atual: {tela}." + (f" Pedido selecionado: {pedido}." if pedido else ""),
        "Resumo operacional agora:",
        json.dumps(resumo, ensure_ascii=False, default=str)[:24_000],
    ]
    return "\n".join(linhas)


def _history(messages: list[dict] | None) -> list[dict]:
    saida: list[dict] = []
    for item in (messages or [])[-MAX_HISTORY:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip()
        content = item.get("content")
        if role not in ("user", "assistant") or content is None:
            continue
        content = str(content).strip()
        if not content:
            continue
        saida.append({"role": role, "content": content[:6000]})
    return saida


def _json_result(value: Any) -> str:
    try:
        texto = json.dumps(value, ensure_ascii=False, default=str)
    except Exception:
        texto = json.dumps({"resultado": str(value)}, ensure_ascii=False)
    return texto[:MAX_TOOL_RESULT]


def ask(
    conn: sqlite3.Connection,
    messages: list[dict] | None,
    *,
    context: dict | None = None,
    state: dict | None = None,
) -> dict[str, Any]:
    try:
        settings = ai_settings.get(conn)
    except Exception:  # noqa: BLE001
        settings = None
    if settings is None or not settings.configured:
        from . import opencode

        if opencode.available():
            return opencode.ask(messages, context=context, state=state)
        return {
            "ok": False,
            "erro": "Nenhuma IA disponível: a chave do DeepSeek não foi configurada.",
            "configurar": True,
            "dica": (
                "Configure a chave do DeepSeek em Configurações → Atendimento "
                "ou instale o OpenCode para usar o modelo gratuito."
            ),
        }
    try:
        key = ai_settings.get_key(conn)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "erro": str(exc)[:300], "configurar": True}

    tools, nomes = build_tools(conn)
    conversa = [
        {"role": "system", "content": _system_prompt(context, state)},
        *_history(messages),
    ]
    usadas: list[str] = []

    for _ in range(MAX_TOOL_ROUNDS):
        payload = {
            "model": settings.model,
            "messages": conversa,
            "temperature": 0.2,
            "max_tokens": 900,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        try:
            resposta = deepseek._post(
                settings.base_url, key, payload, timeout=90
            )
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "erro": str(exc)[:400],
                "configurar": "chave" in str(exc).lower(),
            }
        escolhas = resposta.get("choices") or []
        if not escolhas:
            return {"ok": False, "erro": "O modelo não devolveu resposta."}
        mensagem = escolhas[0].get("message") or {}
        chamadas = mensagem.get("tool_calls") or []
        if not chamadas:
            texto = str(mensagem.get("content") or "").strip()
            if not texto:
                return {"ok": False, "erro": "O agente respondeu vazio."}
            return {
                "ok": True,
                "texto": texto,
                "modelo": settings.model,
                "ferramentas": usadas,
            }

        conversa.append({
            "role": "assistant",
            "content": mensagem.get("content") or "",
            "tool_calls": chamadas,
        })
        for chamada in chamadas:
            funcao = chamada.get("function") or {}
            nome_seguro = str(funcao.get("name") or "")
            nome_real = nomes.get(nome_seguro)
            try:
                argumentos = json.loads(funcao.get("arguments") or "{}")
            except Exception:
                argumentos = {}
            if not isinstance(argumentos, dict):
                argumentos = {}
            if nome_real:
                try:
                    resultado = execute_tool(conn, nome_real, argumentos, state or {})
                    usadas.append(nome_real)
                except Exception as exc:  # noqa: BLE001
                    resultado = {"erro": f"{type(exc).__name__}: {exc}"[:500]}
                    usadas.append(nome_real)
            else:
                resultado = {"erro": "ferramenta não permitida"}
            conversa.append({
                "role": "tool",
                "tool_call_id": chamada.get("id") or "",
                "name": nome_seguro,
                "content": _json_result(resultado),
            })

    return {
        "ok": False,
        "erro": "O agente não concluiu em poucas etapas. Tente pedir de forma mais direta.",
        "ferramentas": usadas,
    }
