"""Supervisor de conversas: quem está esperando resposta e quem fechou.

A regra é simples e conservadora:

- se a última mensagem é do atendente, o cliente está em espera passiva;
- se a última é do cliente e parece um fechamento ("obrigado", "tchau"...),
  a conversa está encerrada;
- qualquer outra mensagem do cliente precisa de resposta.

O supervisor alimenta os campos ``thread.supervisor`` usados pelo console e
cria uma notificação por mensagem pendente, para que nenhum cliente fique
esperando sem alguém saber.
"""

from __future__ import annotations

import re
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


def _normalize(text: str | None) -> str:
    value = unicodedata.normalize("NFKD", text or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^a-z0-9\s?!]", " ", value.lower())
    return re.sub(r"\s+", " ", value).strip()


def is_closing(text: str | None) -> bool:
    """True quando a mensagem do cliente soa como encerramento."""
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


def classify(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Classifica a conversa pela última mensagem."""
    if not messages:
        return {
            "status": "empty",
            "label": "Sem mensagens",
            "needs_reply": False,
            "last_id": None,
            "last_body": "",
            "last_at": None,
            "last_direction": None,
        }
    last = messages[-1]
    base = {
        "last_id": last.get("id"),
        "last_body": str(last.get("body") or ""),
        "last_at": last.get("sent_at"),
        "last_direction": last.get("direction"),
    }
    if last.get("direction") != "in":
        return {
            **base,
            "status": "waiting",
            "label": "Aguardando o cliente",
            "needs_reply": False,
        }
    if is_closing(base["last_body"]):
        return {
            **base,
            "status": "closing",
            "label": "Fechamento",
            "needs_reply": False,
        }
    return {
        **base,
        "status": "needs_reply",
        "label": "Precisa de resposta",
        "needs_reply": True,
    }


def _now() -> int:
    return int(time.time() * 1000)


def scan(conn) -> dict[str, int]:
    """Cria uma notificação para cada mensagem de cliente sem resposta."""
    from .. import alerts
    from .inbound import overview

    data = overview(conn)
    waiting = 0
    created = 0
    for thread in data.get("threads", []):
        verdict = thread.get("supervisor") or {}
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
            ref=f"customer_waiting:{thread['id']}:{verdict.get('last_id') or verdict.get('last_at') or 0}",
            title=f"{thread.get('customer') or 'Cliente'} está esperando",
            body=(verdict.get("last_body") or "Mensagem sem resposta")[:140],
            payload={
                "kind": "customer_waiting",
                "thread_id": thread.get("id"),
                "customer": thread.get("customer"),
                "since": since,
                "age": age,
            },
        )
        if added:
            created += 1
    return {"waiting": waiting, "created": created}


def run_forever(db_path) -> None:
    from ..db import migrate, open_db

    while True:
        try:
            conn = open_db(db_path)
            migrate(conn)
            scan(conn)
            conn.close()
        except Exception as exc:  # noqa: BLE001
            print(f"[supervisor] {str(exc)[:160]}", flush=True)
        time.sleep(30)
