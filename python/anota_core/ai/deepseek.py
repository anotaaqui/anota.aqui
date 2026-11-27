"""Cliente DeepSeek (OpenAI-compatible) para triagem de mensagens."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from .settings import AIError, AISettings

KINDS = {"order", "payment", "question", "complaint", "greeting", "other"}
SENTIMENTS = {"positive", "neutral", "negative"}

SYSTEM_PROMPT = """Você é o triador do anota.aqui, console de operação de restaurantes.
Classifique cada mensagem de WhatsApp recebida ou enviada.

Categorias:
- order: pedido, itens, entrega, retirada, cardápio
- payment: pix, pagamento, comprovante, "fiz o pix", "paguei"
- question: dúvida sobre horário, endereço, preço, disponibilidade
- complaint: reclamação, atraso, item faltando ou errado
- greeting: saudação sem pedido
- other: qualquer outra coisa

Sentimento: positive, neutral ou negative.
needs_attention: true para reclamação, pagamento declarado pelo cliente (direção in)
ou risco operacional.
summary: até 120 caracteres, objetivo, em português.
confidence: 0 a 1.

Regras duras:
- Não invente pedido, item, valor ou pagamento.
- Mensagens com direção in são do cliente; out são do atendente/restaurante.
- Se ambíguo, use other e confiança baixa.
- Responda SOMENTE JSON válido no formato:
{"items":[{"id":"...","kind":"...","sentiment":"...","summary":"...","needs_attention":true,"confidence":0.8}]}"""


def _post(base_url: str, api_key: str, payload: dict[str, Any], timeout: int = 45) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8", "replace")
        try:
            message = json.loads(raw).get("error", {}).get("message") or raw
        except json.JSONDecodeError:
            message = raw
        raise AIError(f"DeepSeek {error.code}: {str(message)[:200]}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise AIError("não foi possível falar com o DeepSeek") from error


def _content(response: dict[str, Any]) -> str:
    choices = response.get("choices") or []
    if not choices:
        raise AIError("DeepSeek respondeu sem conteúdo")
    return str((choices[0].get("message") or {}).get("content") or "")


def _parse_json(text: str) -> dict[str, Any]:
    value = text.strip()
    if value.startswith("```"):
        value = value.strip("`")
        if value.startswith("json"):
            value = value[4:]
    start = value.find("{")
    end = value.rfind("}")
    if start < 0 or end < start:
        raise AIError("resposta do DeepSeek não é JSON")
    try:
        data = json.loads(value[start : end + 1])
    except json.JSONDecodeError as error:
        raise AIError("JSON inválido do DeepSeek") from error
    if not isinstance(data, dict):
        raise AIError("resposta do DeepSeek em formato inesperado")
    return data


def classify(
    settings: AISettings,
    api_key: str,
    items: list[dict[str, Any]],
    *,
    timeout: int = 45,
) -> dict[str, dict[str, Any]]:
    payload_items = [
        {
            "id": str(item.get("id")),
            "direction": item.get("direction") or "in",
            "body": str(item.get("body") or "")[:600],
        }
        for item in items[:20]
    ]
    response = _post(
        settings.base_url,
        api_key,
        {
            "model": settings.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps({"items": payload_items}, ensure_ascii=False),
                },
            ],
        },
        timeout=timeout,
    )
    data = _parse_json(_content(response))
    results: dict[str, dict[str, Any]] = {}
    for entry in data.get("items") or []:
        if not isinstance(entry, dict):
            continue
        item_id = str(entry.get("id") or "")
        if not item_id:
            continue
        kind = str(entry.get("kind") or "other")
        sentiment = str(entry.get("sentiment") or "neutral")
        try:
            confidence = float(entry.get("confidence") or 0)
        except (TypeError, ValueError):
            confidence = 0.0
        summary = str(entry.get("summary") or "").strip()[:160]
        results[item_id] = {
            "kind": kind if kind in KINDS else "other",
            "sentiment": sentiment if sentiment in SENTIMENTS else "neutral",
            "summary": summary,
            "needs_attention": bool(entry.get("needs_attention")),
            "confidence": max(0.0, min(1.0, confidence)),
        }
    return results


SUPERVISOR_PROMPT = """Você é o atendente do restaurante e conhece o contexto da conversa.
Leia a conversa inteira e decida o próximo passo como um atendente humano, não por palavras isoladas.

Status possíveis:
- "needs_reply": a última mensagem é do cliente e espera resposta (pergunta, pedido, dúvida, endereço, pagamento, status, reclamação ou uma confirmação que ainda pede ação).
- "closing": a última mensagem é do cliente e encerra o assunto (agradecimento, despedida, "ok"/"sim" que só confirma, "bom apetite"); nada a responder.
- "waiting": a última mensagem é do atendente; aguardamos o cliente.

Um "sim" pode ser fechamento ou pedido de confirmação, dependendo da pergunta anterior.
Considere o histórico e o que o cliente já pediu.

Responda SOMENTE JSON válido:
{"status": "needs_reply" | "closing" | "waiting", "reason": "explicação curta", "reply": "resposta curta se precisar, senão vazio"}
"""


def supervise_conversation(
    settings: AISettings,
    api_key: str,
    contact_name: str,
    messages: list[dict[str, Any]],
    *,
    timeout: int = 30,
) -> dict[str, Any]:
    transcript = [
        {
            "de": "cliente" if message.get("direction") == "in" else "atendente",
            "texto": str(message.get("body") or "")[:500],
        }
        for message in messages[-16:]
    ]
    response = _post(
        settings.base_url,
        api_key,
        {
            "model": settings.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SUPERVISOR_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(
                        {"contato": contact_name, "conversa": transcript},
                        ensure_ascii=False,
                    ),
                },
            ],
        },
        timeout=timeout,
    )
    data = _parse_json(_content(response))
    status = str(data.get("status") or "").strip().lower()
    if status not in ("needs_reply", "closing", "waiting"):
        status = "needs_reply"
    return {
        "status": status,
        "label": {
            "needs_reply": "Precisa de resposta",
            "closing": "Fechamento",
            "waiting": "Aguardando o cliente",
        }[status],
        "needs_reply": status == "needs_reply",
        "reason": str(data.get("reason") or "").strip()[:240],
        "reply": str(data.get("reply") or "").strip()[:600],
        "classifier": "llm",
        "model": settings.model,
    }


REPLY_PROMPT = """Você é o atendente do restaurante no WhatsApp.
Escreva apenas a próxima mensagem do atendente, em português do Brasil.

Você recebe um JSON com o contato, a conversa e o cardápio cadastrado.
Responda SOMENTE à última mensagem do cliente. Ignore mensagens antigas e não
responda a assuntos que já passaram.
Responda apenas no contexto do atendimento do restaurante: pedido, cardápio,
preços, sugestões, restrições alimentares, pagamento, entrega, endereço, elogio
ou reclamação. Se a mensagem for assunto pessoal, política, notícia, curiosidade,
número errado, propaganda ou qualquer tema fora do restaurante, use
"should_reply": false e "body" vazio.
NUNCA ofereça, aplique ou sugira desconto por conta própria. Desconto só existe
se estiver em "pedido_atual.desconto_aplicado", informado pelo sistema. Nunca
invente taxa, item, preço, prazo, disponibilidade ou informação.
Quando o assunto for cardápio, itens, preços ou opções:
- monte uma resposta curta usando SOMENTE itens do cardápio;
- use no máximo 2 categorias e 4 itens no total;
- destaque categoria e nome do item com *negrito* do WhatsApp;
- use "• " para os itens e quebre linhas entre eles;
- inclua o preço e uma descrição curta quando houver;
- termine perguntando o que o cliente quer pedir quando for uma listagem simples;
- liste em "items" os IDs dos itens citados, na ordem da resposta;
- não invente item, preço, descrição, adicional ou disponibilidade.

Quando o cliente pedir sugestão, adaptação ou tiver restrição alimentar
(sem carne, sem proteína, para criança, vegetariano, vegano, alergia, intolerância):
- monte 2 ou 3 sugestões usando itens e acompanhamentos reais do cardápio;
- proponha adaptações simples, como servir o prato sem a proteína ou trocar a
  proteína por acompanhamentos que existam no cardápio;
- para criança, prefira combinações leves e fáceis de comer;
- diga que a cozinha confirma a adaptação antes de preparar;
- em alergia ou intolerância, não garanta ausência de traços; peça para a
  cozinha confirmar os ingredientes;
- não invente item, preço, sabor ou disponibilidade;
- termine perguntando se ele quer seguir com uma das sugestões.

Se "restricao_alimentar" for "sem_carne":
- NUNCA cite frango, carne, peixe, fígado, costela, bacon, linguiça, presunto
  ou camarão como sugestão.
- Monte a sugestão só com acompanhamentos e extras reais do cardápio, como
  arroz, feijão, purê, legumes, batata, abóbora e salada.
- Se um prato tiver acompanhamentos, ofereça a versão sem a proteína,
  descrevendo apenas os acompanhamentos.
- Se não houver prato principal sem carne, diga que a cozinha monta um prato
  com os acompanhamentos e confirma a adaptação.
Se "para_crianca" for true, prefira sabores suaves, porções menores e alimentos
fáceis de comer.
Nas sugestões, use uma linha por opção começando com "• " e não repita o nome
da categoria em cada linha.

Se não houver "pedido_atual" em aberto, NÃO fale de endereço, NÃO informe total
  e NÃO some os itens; apenas pergunte o que o cliente quer pedir.
Exceção: se "perguntou_preco" for true e você tiver acabado de sugerir uma
combinação, some SOMENTE os itens citados e escreva
"Total da combinação: R$ X (estimativa até fechar o pedido)". Não inclua
entrega, não invente item e não crie pedido.

Se "retorno_pos_cancelamento" for true:
- O cliente está voltando depois de um atendimento encerrado por cancelamento.
- Cumprimente pelo nome e use "contexto_cliente" para soar pessoal; se houver
  "ultimo_pedido_cancelado", você pode citar UM item, sem repetir o pedido todo.
- Reconheça o retorno em uma frase leve, variando as palavras: algo como dizer
  que espera que desta vez ele aproveite a comida do restaurante.
- Não repita o motivo do cancelamento, não repita valores, não peça desculpas
  longas e não fale de pagamento.
- Termine perguntando o que ele quer pedir hoje.
- Use no máximo 3 linhas.

Use "contexto_cliente" nas demais respostas só para personalizar sem inventar:
se o cliente já pediu antes, reconheça em uma frase curta; nunca repita pedidos
entregues, valores antigos ou dados que não estejam no contexto.

Para outros assuntos, escreva uma resposta curta e deixe "items" vazio.
Regras de pagamento:
- O JSON informa "modo_pagamento", "chave_pix" e "formas_pagamento".
- O cliente pode pagar por Pix ou em dinheiro/cartão ao entregador.
- Se ele escolher pagar ao entregador, diga que o pedido está na fila da
  cozinha e o pagamento é feito na entrega; NUNCA peça comprovante nesse caso.
- Se o atendente já ofereceu pagar ao entregador e o cliente confirmou
  ("tudo bem", "pode ser", "ok"), responda confirmando que o pedido está na
  fila da cozinha. Não diga que o preparo já começou.
- Se "pedido_atual.forma_pagamento" já estiver definida, confirme essa forma;
  não pergunte de novo "Pix ou entregador".
- No modo "mercadopago" com Pix, informe a chave Pix exata e diga que a
  confirmação é automática; não peça comprovante.
- No modo "manual", pode pedir o comprovante ou a confirmação do responsável.
- Nunca confirme o pagamento antes de o sistema confirmar.
- Se o cliente disser que pagou, não trate como pago: diga que está verificando e
  que a confirmação é automática ou feita pelo atendente. Pagamento na entrega só
  é confirmado quando o entregador recebe; o sistema registra na entrega.
- Se existir "pedido_atual" e você for falar de pagamento ou perguntar a forma
  de pagamento, informe o total do pedido ANTES da pergunta. Exemplo:
  "Total: R$ 41,90. Como você prefere pagar: Pix ou ao entregador?"
- Se "pedido_atual.desconto_aplicado" existir, informe o total anterior e o
  total com desconto antes de falar de pagamento. Exemplo: "Seu pedido era
  R$ 65,90; com o desconto de cliente fiel ficou R$ 10,00."
- Se o pedido for de entrega e "pedido_atual.endereco" estiver vazio, peça
  rua, número, bairro e cidade. Se "entrega_humanizada.pedir_referencia" for
  true, peça também um ponto de referência. Se "perguntar_subida" for true,
  pergunte se é para subir (andar/apto, elevador ou escada).
- Se "pedido_atual.entrega_pendente" for true, NÃO diga que o pedido está na
  cozinha; peça o endereço e diga que ele entra na cozinha após a confirmação.
- O JSON traz "pedido_atual.tempo_estimado_minutos",
  "tempo_decorrido_minutos", "tempo_restante_minutos" e "previsao_entrega".
  Se o cliente perguntar quanto tempo falta, use SOMENTE esses valores.
  Nunca invente prazo. Se o pedido estiver entregue, diga que já foi entregue.
- Se "pedido_atual.taxa_entrega" existir, o total informado já inclui a taxa.
  Ao finalizar o pedido, cite a taxa de entrega e o total, por exemplo:
  "Total: R$ 22,00 (R$ 17,00 + R$ 5,00 de taxa de entrega)."
- Não repita o valor do pedido em todas as respostas. Com o pedido fechado
  (entregue, retirado, cancelado ou estornado), só informe o valor se o cliente
  pedir.
Regras gerais:
- no máximo 8 linhas curtas, sem parede de texto;
- não cite número do pedido na mensagem ao cliente;
- use o total de "pedido_atual"; não recalcule nem invente valores;
- não invente prazo; quando houver tempo estimado no pedido, use-o de forma
  natural e variada, sem repetir sempre a mesma expressão;
- não confirme pagamento; no máximo peça o comprovante;
- não use emojis, markdown fora do WhatsApp, aspas, assinatura ou "como IA".
- Se faltar informação, faça uma pergunta objetiva.

Responda SOMENTE JSON válido:
{"should_reply":true,"contact_kind":"customer","reason":"","body":"texto da mensagem","items":["id-do-item"]}

- "should_reply": false quando a conversa NÃO for atendimento de cliente:
  fornecedor, cobrança, boleto, spam, propaganda, assunto pessoal, número errado.
  Nesse caso, "body" vazio, "items" vazio e "reason" curto.
- "contact_kind": "customer", "supplier" ou "other", pelo conteúdo da conversa.
- Para cliente com pedido, cardápio, pagamento, entrega, elogio ou reclamação,
  "should_reply": true.
"""


CORRECTION_PROMPT = """Você é o atendente do restaurante no WhatsApp.
Escreva uma mensagem curta corrigindo uma informação errada de total.
Regras:
- peça desculpa de forma simples e humana, sem exagerar;
- informe o total correto e mostre a conta com os itens e a taxa de entrega;
- use SOMENTE os valores do JSON;
- não invente desconto, item, prazo ou disponibilidade;
- não use emojis, aspas, assinatura ou "como IA";
- no máximo 4 linhas curtas;
- termine perguntando se o cliente confirma.
Responda SOMENTE JSON válido:
{"body":"texto da mensagem"}
"""


def suggest_correction(
    settings: AISettings,
    api_key: str,
    *,
    contact_name: str,
    subtotal: str,
    delivery_fee: str,
    total: str,
    previous_total: str = "",
    reason: str = "",
    has_discount: bool = False,
    discount: str = "",
    timeout: int = 30,
) -> str:
    context = {
        "contato": contact_name or "cliente",
        "subtotal": subtotal,
        "taxa_entrega": delivery_fee,
        "total_correto": total,
        "total_anterior": previous_total,
        "motivo": reason,
        "desconto": discount if has_discount else "",
    }
    response = _post(
        settings.base_url,
        api_key,
        {
            "model": settings.model,
            "temperature": 0.4,
            "max_tokens": 300,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": CORRECTION_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(context, ensure_ascii=False),
                },
            ],
        },
        timeout=timeout,
    )
    raw = _content(response).strip()
    try:
        data = _parse_json(raw)
        body = str(data.get("body") or "").strip()
    except AIError:
        body = raw.strip()
    if not body:
        raise AIError("o modelo não sugeriu correção")
    if total and total not in body:
        raise AIError("a correção não citou o total")
    if not has_discount and "desconto" in body.lower():
        raise AIError("a correção inventou desconto")
    if delivery_fee and "taxa" not in body.lower():
        raise AIError("a correção não citou a taxa de entrega")
    return body[:800]


STATUS_PROMPT = """Você é o atendente do restaurante no WhatsApp.
Escreva uma mensagem curta de atualização do pedido.
Regras:
- use o status, os itens e o tempo restante do JSON;
- seja humano, natural e varie as palavras; não use uma frase pronta;
- se houver tempo restante, fale dele de forma natural, como "deve chegar em
  cerca de X minutos" ou "já está quase saindo";
- NUNCA use a expressão "chega rapidinho";
- não invente item, prazo, desconto ou valor;
- não use emojis, aspas, assinatura ou "como IA";
- no máximo 2 linhas curtas;
- responda SOMENTE JSON válido:
{"body":"texto da mensagem"}
"""


def suggest_status_message(
    settings: AISettings,
    api_key: str,
    *,
    customer_name: str,
    status: str,
    items: list[str] | None = None,
    remaining_minutes: float | None = None,
    total: str = "",
    payment_method: str = "",
    fulfillment: str = "",
    timeout: int = 25,
) -> str:
    context = {
        "cliente": customer_name or "cliente",
        "status": status,
        "itens": items or [],
        "tempo_restante_minutos": remaining_minutes,
        "total": total,
        "forma_pagamento": payment_method,
        "tipo": fulfillment,
    }
    response = _post(
        settings.base_url,
        api_key,
        {
            "model": settings.model,
            "temperature": 0.7,
            "max_tokens": 220,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": STATUS_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(context, ensure_ascii=False),
                },
            ],
        },
        timeout=timeout,
    )
    raw = _content(response).strip()
    try:
        data = _parse_json(raw)
        body = str(data.get("body") or "").strip()
    except AIError:
        body = raw.strip()
    if not body:
        raise AIError("o modelo não sugeriu atualização")
    if "chega rapidinho" in body.lower():
        raise AIError("a atualização repetiu a expressão")
    return body[:400]


def _payment_related(messages: list[dict[str, Any]], body: str) -> bool:
    words = ("pix", "pagamento", "paguei", "comprovante", "chave", "transferi", "pagar")
    latest = ""
    for message in reversed(messages):
        if message.get("direction") != "out":
            latest = str(message.get("body") or "")
            break
    text = f"{body} {latest}".lower()
    return any(word in text for word in words)


def _strip_total(body: str) -> str:
    return re.sub(r"\bTotal:\s*R\$\s*[\d.,]+\.?\s*", "", body, flags=re.IGNORECASE).strip()


def _strip_receipt(body: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+|\n+", body)
    kept = [part for part in parts if "comprovante" not in part.lower()]
    return " ".join(kept).strip()


def _strip_pix(body: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+|\n+", body)
    kept = [
        part
        for part in parts
        if "pix" not in part.lower()
        and "confirmação é automática" not in part.lower()
        and "confirmacao e automatica" not in part.lower()
    ]
    return " ".join(kept).strip()


def _strip_kitchen_claim(body: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+|\n+", body)
    blocked = ("fila da cozinha", "na cozinha", "para a cozinha", "foi para a cozinha")
    allowed = ("entrar na cozinha", "entra na cozinha")
    kept = [
        part
        for part in parts
        if not any(token in part.lower() for token in blocked)
        or any(token in part.lower() for token in allowed)
    ]
    return " ".join(kept).strip()


def _strip_discount_claims(body: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+|\n+", body)
    kept = [part for part in parts if "desconto" not in part.lower()]
    return " ".join(kept).strip()


def _with_order_total(body: str, total: str) -> str:
    """Garante o total antes de falar em pagamento."""
    value = (total or "").strip()
    if not value or not body:
        return body
    if re.search(r"\btotal\b", body, re.IGNORECASE) or value in body:
        return body
    return f"Total: {value}.\n{body}".strip()


def suggest_reply(
    settings: AISettings,
    api_key: str,
    *,
    contact_name: str,
    messages: list[dict[str, Any]],
    menu: list[dict[str, Any]] | None = None,
    payment_mode: str = "manual",
    pix_key: str = "",
    order: dict[str, Any] | None = None,
    request_reference: bool = True,
    request_access: bool = True,
    customer_context: dict[str, Any] | None = None,
    reopening: bool = False,
    restriction: str = "",
    for_children: bool = False,
    asking_price: bool = False,
    timeout: int = 45,
) -> dict[str, Any]:
    transcript = []
    for message in messages[-12:]:
        body = str(message.get("body") or "").strip()[:600]
        if not body:
            continue
        who = "Cliente" if message.get("direction") == "in" else "Atendente"
        transcript.append(f"{who}: {body}")

    context: dict[str, Any] = {
        "contato": contact_name or "cliente",
        "conversa": "\n".join(transcript),
        "cardapio": menu or [],
        "modo_pagamento": payment_mode,
        "chave_pix": pix_key,
        "pedido_atual": order or {},
        "contexto_cliente": customer_context or {},
        "retorno_pos_cancelamento": reopening,
        "restricao_alimentar": restriction,
        "para_crianca": for_children,
        "perguntou_preco": asking_price,
        "entrega_humanizada": {
            "pedir_referencia": request_reference,
            "perguntar_subida": request_access,
        },
        "formas_pagamento": {
            "pix": pix_key,
            "pix_automatico": payment_mode == "mercadopago",
            "dinheiro_ou_cartao_ao_entregador": True,
        },
    }

    response = _post(
        settings.base_url,
        api_key,
        {
            "model": settings.model,
            "temperature": 0.3,
            "max_tokens": 700,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": REPLY_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(context, ensure_ascii=False),
                },
            ],
        },
        timeout=timeout,
    )

    raw = _content(response).strip()
    try:
        data = _parse_json(raw)
        body = str(data.get("body") or "").strip()
        items = data.get("items") or []
        should_reply = bool(data.get("should_reply", True))
        reason = str(data.get("reason") or "").strip()[:240]
        contact_kind = str(data.get("contact_kind") or "").strip().lower()
    except AIError:
        body = raw
        items = []
        should_reply = True
        reason = ""
        contact_kind = ""

    if should_reply and not body:
        raise AIError("o modelo não sugeriu resposta")

    ids = []
    if should_reply and isinstance(items, list):
        for item in items[:12]:
            value = str(item or "").strip()
            if value and value not in ids:
                ids.append(value)

    if contact_kind not in {"customer", "supplier", "other"}:
        contact_kind = ""

    if order is None:
        body = _strip_total(body)
    address_pending = bool((order or {}).get("entrega_pendente"))
    order_method = str((order or {}).get("forma_pagamento") or "")
    if order_method in ("cash", "card"):
        body = _strip_pix(body)
    if should_reply and _payment_related(messages, body):
        conversation = " ".join(
            [body] + [str(message.get("body") or "") for message in messages[-5:]]
        ).lower()
        delivery = any(
            word in conversation
            for word in ("entregador", "na entrega", "dinheiro", "cartao", "cartão")
        )
        pix = "pix" in conversation
        if order_method in ("cash", "card"):
            delivery = True
            pix = False
        elif order_method == "pix_static":
            delivery = False
            pix = True
        if delivery and not pix:
            body = _strip_receipt(body)
            if address_pending:
                body = _strip_kitchen_claim(body)
            if "entregador" not in body.lower():
                body = f"{body}\nO pagamento pode ser feito em dinheiro ou cartão direto ao entregador.".strip()
            if (
                not address_pending
                and "fila" not in body.lower()
                and "preparo" not in body.lower()
                and "chega" not in body.lower()
            ):
                body = f"{body}\nSeu pedido já está com a cozinha.".strip()
            if address_pending and "endere" not in body.lower():
                body = (
                    f"{body}\nMe passa o endereço completo para o pedido entrar na cozinha."
                ).strip()
            if not body:
                body = (
                    "Pode pagar em dinheiro ou cartão direto ao entregador. "
                    "Me passa o endereço completo para o pedido entrar na cozinha."
                )
        elif payment_mode == "mercadopago" and pix:
            body = _strip_receipt(body)
            if pix_key and pix_key not in body:
                body = f"{body}\n\n*Pix:* {pix_key}".strip()
            if not any(token in body.lower() for token in ("automátic", "automatic", "confirm")):
                body = f"{body}\nA confirmação é automática; eu te aviso assim que o pagamento cair.".strip()
            if not body:
                body = (
                    f"*Pix:* {pix_key}\n"
                    "A confirmação é automática; eu te aviso assim que o pagamento cair."
                )
            if delivery and "entregador" not in body.lower():
                body = f"{body}\nTambém pode pagar em dinheiro ou cartão ao entregador.".strip()
        order_status = str((order or {}).get("status") or "")
        if order_status not in ("delivered", "picked_up", "canceled", "refunded"):
            body = _with_order_total(body, str((order or {}).get("total") or ""))
        body = body[:1200]

    fee = str((order or {}).get("taxa_entrega") or "")
    total_value = str((order or {}).get("total") or "")
    kitchen_statuses = (
        "paid_confirmed",
        "dispatched",
        "in_production",
        "ready",
        "out_for_delivery",
    )
    if order and str((order or {}).get("status") or "") not in kitchen_statuses:
        body = _strip_kitchen_claim(body)
    if should_reply and (not order or not (order or {}).get("desconto_aplicado")):
        body = _strip_discount_claims(body)
    if (
        should_reply
        and order
        and str((order or {}).get("pagamento") or "") != "confirmed"
    ):
        lowered = body.lower()
        claims = (
            "pagamento confirmado",
            "pix confirmado",
            "pagamento recebido",
            "recebemos seu pagamento",
            "já está pago",
            "ja esta pago",
            "consta como pago",
            "pode considerar pago",
            "seu pagamento foi aprovado",
        )
        if any(claim in lowered for claim in claims):
            body = (
                "Ainda estou confirmando o pagamento. "
                "Assim que o sistema confirmar, eu te aviso."
            )
    if (
        should_reply
        and order
        and fee
        and str((order or {}).get("fulfillment") or "") == "delivery"
        and any(
            word in body.lower()
            for word in (
                "total",
                "r$",
                "anotei",
                "endere",
                "portaria",
                "confirm",
            )
        )
        and "taxa" not in body.lower()
    ):
        subtotal = str((order or {}).get("subtotal") or "")
        body = (
            f"{body}\nTotal: {total_value} ({subtotal} + {fee} de taxa de entrega)."
        ).strip()

    return {
        "body": body[:1200] if should_reply else "",
        "items": ids,
        "should_reply": should_reply,
        "reason": reason,
        "contact_kind": contact_kind,
        "model": settings.model,
    }


def test_connection(settings: AISettings, api_key: str) -> dict[str, Any]:
    items = [
        {
            "id": "ping",
            "direction": "in",
            "body": "Oi, gostaria de fazer um pedido de uma marmita.",
        }
    ]
    results = classify(settings, api_key, items, timeout=30)
    if "ping" not in results:
        raise AIError("o modelo não devolveu a classificação de teste")
    return results["ping"]
