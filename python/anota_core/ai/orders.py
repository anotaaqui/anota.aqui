"""Extração de pedidos a partir da conversa, por LLM.

O modelo escolhe itens do cardápio por ID e aponta observações. Preços,
descontos e total são calculados pelo companion; o modelo nunca devolve preço.
"""

from __future__ import annotations

import json
from typing import Any

from .deepseek import _content, _parse_json, _post
from .settings import AIError, AISettings

ORDER_PROMPT = """Você é o maître do restaurante no WhatsApp.
Analise a conversa, o cardápio cadastrado e os pedidos recentes do cliente.

Responda SOMENTE JSON válido:
{
  "intent": "new_order" | "repeat_order" | "order_update" | "not_order",
  "reference_order": 12,
  "items": [{"id":"id-do-item","qty":1,"notes":"sem cebola"}],
  "notes": "observação do pedido",
  "fulfillment": "delivery" | "pickup" | null,
  "address": {
    "street": "rua ou avenida",
    "number": "número",
    "complement": "apto, casa",
    "reference": "ponto de referência",
    "access_notes": "subir? andar/apto, elevador, portaria, escada",
    "district": "bairro",
    "city": "cidade",
    "state": "UF",
    "postal_code": "CEP"
  },
  "discount_cents": 0,
  "stated_total_cents": null,
  "confidence": 0.0
}

Regras duras:
- Use somente IDs de itens do cardápio. Nunca invente item.
- Nunca devolva preço, taxa ou total; o sistema calcula.
- "new_order": pedido novo. Só considere pedido quando o cliente escolher itens
  e quantidades ou disser "quero pedir". "Quero ver", "quero saber", "quais as
  opções", "me mostra", "tem mais opções", "o que tem" e "quanto custa" são
  consultas, NÃO pedido: use intent="not_order".
- Considere apenas a última mensagem e o contexto imediatamente anterior.
  Ignore listas antigas de cardápio e pedidos de ver opções.
- "repeat_order": cliente pede "o mesmo de ontem/da última vez" ou cita um
  pedido anterior. Preencha reference_order com o número e os itens.
- "order_update": cliente altera um pedido ainda em aberto. Use reference_order.
- "not_order": conversa que não é pedido (fornecedor, cobrança, spam, dúvida
  genérica, assunto pessoal). Nesse caso, items vazio.
- "items[].notes": detalhes por item, como "sem cebola", "bem passado",
  "adicional de bacon", "sem salada".
- "notes": detalhes do pedido inteiro, ponto de referência, troco.
- "address": preencha SOMENTE se o cliente informou o endereço. Nunca invente
  rua, número, bairro, cidade ou CEP. Se faltar algum campo, deixe null.
  Use "reference" para ponto de referência e "access_notes" para "é para subir?",
  andar/apto, elevador, portaria ou escada.
- "fulfillment": "delivery" quando o cliente pedir entrega; "pickup" quando
  disser que vai buscar/retirar; null se não estiver claro.
- "discount_cents" e "stated_total_cents" só quando o cliente ou o atendente
  informar explicitamente um desconto ou valor. Caso contrário, 0 e null.
- qty entre 1 e 20. Confiança de 0 a 1.
"""


def extract(
    settings: AISettings,
    api_key: str,
    *,
    contact_name: str,
    messages: list[dict[str, Any]],
    menu: list[dict[str, Any]],
    recent_orders: list[dict[str, Any]],
    timeout: int = 45,
) -> dict[str, Any]:
    transcript = []
    for message in messages[-16:]:
        body = str(message.get("body") or "").strip()[:600]
        if not body:
            continue
        who = "Cliente" if message.get("direction") == "in" else "Atendente"
        transcript.append(f"{who}: {body}")

    context = {
        "contato": contact_name or "cliente",
        "conversa": "\n".join(transcript),
        "cardapio": menu,
        "pedidos_recentes": recent_orders,
    }

    response = _post(
        settings.base_url,
        api_key,
        {
            "model": settings.model,
            "temperature": 0,
            "max_tokens": 700,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": ORDER_PROMPT},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
        },
        timeout=timeout,
    )

    raw = _content(response).strip()
    try:
        data = _parse_json(raw)
    except AIError as error:
        raise AIError("não foi possível interpretar o pedido") from error
    if not isinstance(data, dict):
        raise AIError("resposta de pedido em formato inesperado")

    intent = str(data.get("intent") or "not_order")
    if intent not in {"new_order", "repeat_order", "order_update", "not_order"}:
        intent = "not_order"

    reference = data.get("reference_order")
    try:
        reference = int(reference) if reference not in (None, "", 0) else None
    except (TypeError, ValueError):
        reference = None

    items = []
    for entry in data.get("items") or []:
        if not isinstance(entry, dict):
            continue
        item_id = str(entry.get("id") or "").strip()
        if not item_id:
            continue
        try:
            qty = int(entry.get("qty") or 1)
        except (TypeError, ValueError):
            qty = 1
        qty = max(1, min(20, qty))
        notes = str(entry.get("notes") or "").strip()[:160] or None
        items.append({"id": item_id, "qty": qty, "notes": notes})

    def _cents(value: Any) -> int:
        try:
            return max(0, int(value or 0))
        except (TypeError, ValueError):
            return 0

    stated_total = data.get("stated_total_cents")
    try:
        stated_total = int(stated_total) if stated_total not in (None, "", 0) else None
    except (TypeError, ValueError):
        stated_total = None

    try:
        confidence = float(data.get("confidence") or 0)
    except (TypeError, ValueError):
        confidence = 0.0

    fulfillment = str(data.get("fulfillment") or "")
    if fulfillment not in {"delivery", "pickup"}:
        fulfillment = ""

    return {
        "intent": intent,
        "reference_order": reference,
        "items": items,
        "notes": str(data.get("notes") or "").strip()[:400] or None,
        "fulfillment": fulfillment or None,
        "discount_cents": _cents(data.get("discount_cents")),
        "stated_total_cents": stated_total,
        "confidence": max(0.0, min(1.0, confidence)),
    }
