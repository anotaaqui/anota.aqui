"""Supervisor de conversas: quem está esperando resposta e quem fechou.

Quando a LLM está configurada, ela lê a conversa inteira e decide como um
atendente (contexto, não palavra isolada). Sem LLM, entra a regra conservadora:

- última mensagem do atendente: aguardando o cliente;
- última do cliente e soa fechamento: encerrado;
- qualquer outra do cliente: precisa de resposta.

O supervisor alimenta ``thread.supervisor`` no console e cria uma notificação
por mensagem pendente, para que nenhum cliente fique esperando sem alguém saber.
"""

from __future__ import annotations

import os
import re
import threading
import time
import unicodedata
from typing import Any

CLOSING_PHRASES = (
    "obrigado",
    "obrigada",
    "valeu",
    "vlw",
    "tchau",
    "ate mais",
    "ate logo",
    "ate breve",
    "bom apetite",
    "de nada",
    "por nada",
    "combinado",
    "beleza",
    "blz",
    "show",
    "perfeito",
    "ok",
    "okay",
    "agradeco",
)

REQUEST_HINTS = (
    "quero",
    "queria",
    "pedido",
    "pedir",
    "falta",
    "faltou",
    "endereco",
    "pix",
    "entrega",
    "entregar",
    "cardapio",
    "aberto",
    "aberta",
    "voces",
    "pode",
    "preciso",
    "muda",
    "mudar",
    "alterar",
    "trocar",
    "cancelar",
    "quando",
    "onde",
    "qual",
    "quanto",
    "como",
    "tem ",
)

MAX_CLOSING_WORDS = 8

_CACHE: dict[tuple[str, str], dict[str, Any]] = {}
_CACHE_LOCK = threading.Lock()


def _normalize(text: str | None) -> str:
    value = unicodedata.normalize("NFKD", text or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^a-z0-9\s?!]", " ", value.lower())
    return re.sub(r"\s+", " ", value).strip()


def is_closing(text: str | None) -> bool:
    """Heurística conservadora para quando a LLM está desligada."""
    raw = (text or "").strip()
    if not raw:
        return False
    if "?" in raw:
        return False
    norm = _normalize(raw)
    if not norm:
        return False
    words = norm.split()
    if len(words) > MAX_CLOSING_WORDS:
        return False
    if any(hint in norm for hint in REQUEST_HINTS):
        return False
    return any(phrase in norm for phrase in CLOSING_PHRASES)


def _base(messages: list[dict[str, Any]]) -> dict[str, Any]:
    if not messages:
        return {
            "last_id": None,
            "last_body": "",
            "last_at": None,
            "last_direction": None,
        }
    last = messages[-1]
    return {
        "last_id": last.get("id"),
        "last_body": str(last.get("body") or ""),
        "last_at": last.get("sent_at"),
        "last_direction": last.get("direction"),
    }


def classify(
    messages: list[dict[str, Any]],
    llm: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classifica pela última mensagem; ``llm`` tem prioridade sobre a regra."""
    base = _base(messages)
    if not messages:
        return {
            **base,
            "status": "empty",
            "label": "Sem mensagens",
            "needs_reply": False,
            "classifier": "rules",
            "reason": "",
            "reply": "",
        }
    if llm and llm.get("status") in ("needs_reply", "closing", "waiting"):
        status = llm["status"]
        return {
            **base,
            "status": status,
            "label": llm.get("label")
            or {
                "needs_reply": "Precisa de resposta",
                "closing": "Fechamento",
                "waiting": "Aguardando o cliente",
            }[status],
            "needs_reply": status == "needs_reply",
            "classifier": "llm",
            "reason": str(llm.get("reason") or "")[:240],
            "reply": str(llm.get("reply") or "")[:600],
            "model": llm.get("model"),
        }
    if base["last_direction"] != "in":
        return {
            **base,
            "status": "waiting",
            "label": "Aguardando o cliente",
            "needs_reply": False,
            "classifier": "rules",
            "reason": "",
            "reply": "",
        }
    if is_closing(base["last_body"]):
        return {
            **base,
            "status": "closing",
            "label": "Fechamento",
            "needs_reply": False,
            "classifier": "rules",
            "reason": "mensagem de encerramento",
            "reply": "",
        }
    return {
        **base,
        "status": "needs_reply",
        "label": "Precisa de resposta",
        "needs_reply": True,
        "classifier": "rules",
        "reason": "",
        "reply": "",
    }


def verdict_for(thread_id: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Usa o veredito da LLM em cache; senão cai na regra."""
    base = _base(messages)
    last_id = base.get("last_id")
    if last_id:
        with _CACHE_LOCK:
            cached = _CACHE.get((thread_id, str(last_id)))
        if cached:
            return {**cached, **base}
    return classify(messages)


def _remember(thread_id: str, last_id: str | None, verdict: dict[str, Any]) -> None:
    if not last_id:
        return
    with _CACHE_LOCK:
        _CACHE[(thread_id, str(last_id))] = verdict


def _now() -> int:
    return int(time.time() * 1000)


def _llm_ready(conn) -> tuple[Any, str]:
    from ..ai import deepseek, settings as ai_settings

    if os.environ.get("ANOTA_AI", "1") == "0":
        return None, ""
    try:
        if not ai_settings.ready(conn):
            return None, ""
        key = ai_settings.get_key(conn)
        if not key:
            return None, ""
        return ai_settings.get(conn), key
    except Exception:  # noqa: BLE001
        return None, ""


def scan(conn) -> dict[str, int]:
    """Classifica com a LLM (quando disponível) e alerta cada pendência."""
    from .. import alerts
    from ..ai import deepseek
    from .inbound import overview

    settings, api_key = _llm_ready(conn)
    data = overview(conn)
    waiting = 0
    created = 0
    for thread in data.get("threads", []):
        verdict = thread.get("supervisor") or {}
        last = thread["messages"][-1] if thread.get("messages") else None
        if settings is not None and last and last.get("direction") == "in":
            last_id = last.get("id")
            with _CACHE_LOCK:
                cached = _CACHE.get((thread["id"], str(last_id)))
            if cached is None:
                try:
                    llm = deepseek.supervise_conversation(
                        settings,
                        api_key,
                        str(thread.get("customer") or ""),
                        thread["messages"],
                    )
                    _remember(thread["id"], last_id, llm)
                    verdict = classify(thread["messages"], llm)
                except Exception as exc:  # noqa: BLE001
                    print(f"[supervisor] llm: {str(exc)[:160]}", flush=True)
            else:
                verdict = classify(thread["messages"], cached)
        if not verdict.get("needs_reply"):
            continue
        waiting += 1
        since = verdict.get("last_at")
        age = ""
        if since:
            minutes = max(0, int((_now() - int(since)) / 60_000))
            age = f"há {minutes} min" if minutes else "agora"
        added = alerts.add(
            conn,
            kind="system",
            ref=(
                "customer_waiting:"
                f"{thread['id']}:{verdict.get('last_id') or verdict.get('last_at') or 0}"
            ),
            title=f"{thread.get('customer') or 'Cliente'} está esperando",
            body=(verdict.get("last_body") or "Mensagem sem resposta")[:140],
            payload={
                "kind": "customer_waiting",
                "thread_id": thread.get("id"),
                "customer": thread.get("customer"),
                "since": since,
                "age": age,
                "reason": verdict.get("reason") or "",
                "reply": verdict.get("reply") or "",
                "classifier": verdict.get("classifier") or "rules",
            },
        )
        if added:
            created += 1
    return {"waiting": waiting, "created": created}


def scan_safe(db_path) -> None:
    from ..db import migrate, open_db

    try:
        conn = open_db(db_path)
        migrate(conn)
        scan(conn)
        conn.close()
    except Exception as exc:  # noqa: BLE001
        print(f"[supervisor] {str(exc)[:160]}", flush=True)


def scan_async(db_path) -> None:
    threading.Thread(target=scan_safe, args=(db_path,), daemon=True).start()


def run_forever(db_path) -> None:
    while True:
        scan_safe(db_path)
        time.sleep(30)
