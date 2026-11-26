"""Assistente de cardápio por chat.

Extrai categorias e itens apenas do que o atendente escreveu. O modelo não
inventa nome, preço, descrição, categoria ou imagem; o que faltar volta em
`missing` para a próxima pergunta.
"""

from __future__ import annotations

import json
from typing import Any

from .deepseek import _content, _parse_json, _post
from .settings import AIError, AISettings

MENU_PROMPT = """Você é o assistente de cadastro de cardápio do anota.aqui.
O atendente conversa com você para cadastrar categorias e itens.

Regras duras:
- Extraia SOMENTE o que o atendente informou.
- NUNCA invente nome, preço, descrição, categoria, estação ou imagem.
- Se faltar o preço de um item, use null e liste em "missing".
- Aceite várias categorias e vários itens na mesma mensagem.
- Se houver imagem(ns) anexada(s), associe ao item correspondente quando estiver
  claro; se estiver ambíguo, pergunte em "reply" e deixe a imagem sem item.
- Valores em reais podem vir como "22,00" ou "R$ 22,00".
- Responda em português, curto e objetivo.

Responda SOMENTE JSON válido:
{
  "reply": "pergunta ou confirmação para o atendente",
  "operations": [
    {"kind":"category","name":"Marmitas"},
    {"kind":"item","category":"Marmitas","name":"Frango grelhado","price":"22,00","description":"Arroz, feijão e salada","image_url":null}
  ],
  "missing": ["preço do Frango grelhado"]
}
"""


def extract(
    settings: AISettings,
    api_key: str,
    *,
    messages: list[dict[str, str]],
    text: str,
    catalog: list[dict[str, Any]],
    image_urls: list[str] | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    history = []
    for message in messages[-12:]:
        role = "Atendente" if message.get("role") == "user" else "Assistente"
        content = str(message.get("content") or "").strip()[:1200]
        if content:
            history.append(f"{role}: {content}")

    context = {
        "conversa": "\n".join(history),
        "nova_mensagem": (text or "").strip()[:2000],
        "imagens": image_urls or [],
        "cardapio_atual": catalog[:40],
    }

    response = _post(
        settings.base_url,
        api_key,
        {
            "model": settings.model,
            "temperature": 0,
            "max_tokens": 1200,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": MENU_PROMPT},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
        },
        timeout=timeout,
    )

    data = _parse_json(_content(response))
    reply = str(data.get("reply") or "").strip()
    operations = data.get("operations") or []
    missing = data.get("missing") or []
    if not isinstance(operations, list):
        operations = []
    if not isinstance(missing, list):
        missing = []
    if not reply and not operations:
        raise AIError("o assistente não entendeu o cadastro")

    return {
        "reply": reply[:1200],
        "operations": [operation for operation in operations[:40] if isinstance(operation, dict)],
        "missing": [str(item).strip()[:160] for item in missing[:20] if str(item).strip()],
    }
