import json

from anota_core.ai import deepseek
from anota_core.ai import settings as ai_settings
from anota_core.db import make_test_db


def test_configuracao_cifrada_e_hint() -> None:
    conn = make_test_db()
    current = ai_settings.get(conn)
    assert current.enabled is False
    assert current.configured is False

    updated = ai_settings.update(
        conn,
        enabled=True,
        model="deepseek-chat",
        base_url="https://api.deepseek.com",
        api_key="sk-test-1234567890",
    )
    assert updated.enabled is True
    assert updated.configured is True
    assert updated.hint == "7890"
    assert ai_settings.get_key(conn) == "sk-test-1234567890"

    snapshot = ai_settings.snapshot(conn)
    assert snapshot["enabled"] is True
    assert snapshot["hint"] == "7890"
    assert "sk-test" not in json.dumps(snapshot)
    conn.close()


def test_remover_chave_desativa_llm() -> None:
    conn = make_test_db()
    ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    assert ai_settings.ready(conn) is True
    cleared = ai_settings.clear_key(conn)
    assert cleared.configured is False
    assert cleared.enabled is False
    assert ai_settings.ready(conn) is False
    snapshot = ai_settings.snapshot(conn)
    assert snapshot["hint"] is None
    assert "sk-test" not in json.dumps(snapshot)
    conn.close()


def test_ativar_sem_chave_falha() -> None:
    conn = make_test_db()
    try:
        ai_settings.update(conn, enabled=True)
    except ai_settings.AIError:
        pass
    else:
        raise AssertionError("deveria exigir chave")
    conn.close()


def test_total_aparece_antes_da_forma_de_pagamento() -> None:
    body = "Como você prefere pagar: Pix ou ao entregador?"
    result = deepseek._with_order_total(body, "R$ 41,90")
    assert result.startswith("Total: R$ 41,90.")
    assert "Como você prefere pagar" in result

    already = "Total: R$ 41,90. Como você prefere pagar?"
    assert deepseek._with_order_total(already, "R$ 41,90") == already
    assert deepseek._with_order_total(body, "") == body


def test_sugestao_respeita_pagamento_na_entrega_e_mostra_total(monkeypatch) -> None:
    conn = make_test_db()
    settings = ai_settings.update(
        conn,
        enabled=True,
        model="deepseek-chat",
        base_url="https://api.deepseek.com",
        api_key="sk-test-1234567890",
    )

    def fake_post(base_url, api_key, payload, timeout=45):
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "should_reply": True,
                                "contact_kind": "customer",
                                "body": "Como você prefere pagar?",
                                "items": [],
                            }
                        )
                    }
                }
            ]
        }

    monkeypatch.setattr(deepseek, "_post", fake_post)
    result = deepseek.suggest_reply(
        settings,
        "sk-test-1234567890",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "quero pagar no pix"}],
        payment_mode="mercadopago",
        pix_key="21973653325",
        order={"forma_pagamento": "cash", "total": "R$ 10,00"},
    )
    body = result["body"]
    assert body.startswith("Total: R$ 10,00.")
    assert "Pix:" not in body
    assert "entregador" in body
    conn.close()


def test_pedido_fechado_nao_repete_total(monkeypatch) -> None:
    conn = make_test_db()
    settings = ai_settings.update(
        conn,
        enabled=True,
        model="deepseek-chat",
        base_url="https://api.deepseek.com",
        api_key="sk-test-1234567890",
    )

    def fake_post(base_url, api_key, payload, timeout=45):
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "should_reply": True,
                                "contact_kind": "customer",
                                "body": "Como prefere pagar?",
                                "items": [],
                            }
                        )
                    }
                }
            ]
        }

    monkeypatch.setattr(deepseek, "_post", fake_post)
    result = deepseek.suggest_reply(
        settings,
        "sk-test-1234567890",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "chegou?"}],
        payment_mode="mercadopago",
        pix_key="21973653325",
        order={
            "status": "delivered",
            "forma_pagamento": "cash",
            "total": "R$ 10,00",
        },
    )
    assert "R$ 10,00" not in result["body"]
    conn.close()


def test_cardapio_sem_pedido_nao_mostra_total_nem_pagamento(monkeypatch) -> None:
    conn = make_test_db()
    settings = ai_settings.update(
        conn,
        enabled=True,
        model="deepseek-chat",
        base_url="https://api.deepseek.com",
        api_key="sk-test-1234567890",
    )

    def fake_post(base_url, api_key, payload, timeout=45):
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "should_reply": True,
                                "contact_kind": "customer",
                                "body": "Total: R$ 212,00.\nTemos Frango à Milanesa R$ 24,00. Quer pedir algum?",
                                "items": [],
                            }
                        )
                    }
                }
            ]
        }

    monkeypatch.setattr(deepseek, "_post", fake_post)
    result = deepseek.suggest_reply(
        settings,
        "sk-test-1234567890",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "o que tem para almoçar?"}],
        payment_mode="mercadopago",
        pix_key="21973653325",
        order=None,
    )
    assert "Total:" not in result["body"]
    assert "entregador" not in result["body"]
    assert "fila da cozinha" not in result["body"]
    conn.close()


def test_classificacao_json(monkeypatch) -> None:
    conn = make_test_db()
    settings = ai_settings.update(
        conn,
        enabled=True,
        model="deepseek-chat",
        base_url="https://api.deepseek.com",
        api_key="sk-test-1234567890",
    )

    payload = {
        "items": [
            {
                "id": "m1",
                "kind": "order",
                "sentiment": "positive",
                "summary": "Cliente quer uma marmita.",
                "needs_attention": False,
                "confidence": 0.88,
            },
            {
                "id": "m2",
                "kind": "payment",
                "sentiment": "neutral",
                "summary": "Cliente declara o Pix.",
                "needs_attention": True,
                "confidence": 0.91,
            },
        ]
    }

    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {
            "choices": [{"message": {"content": json.dumps(payload)}}]
        },
    )

    results = deepseek.classify(
        settings,
        "sk-test",
        [
            {"id": "m1", "direction": "in", "body": "Quero uma marmita"},
            {"id": "m2", "direction": "in", "body": "Fiz o pix"},
        ],
    )
    assert results["m1"]["kind"] == "order"
    assert results["m2"]["kind"] == "payment"
    assert results["m2"]["needs_attention"] is True
    assert results["m2"]["confidence"] == 0.91
    conn.close()


def test_sugestao_de_resposta(monkeypatch) -> None:
    content = json.dumps(
        {
            "body": "*Marmitas*\n• *Frango* — R$ 22,00\n  Arroz, feijão e salada",
            "items": ["item-1"],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[
            {"direction": "in", "body": "Oi"},
            {"direction": "out", "body": "Olá, tudo bem?"},
            {"direction": "in", "body": "Quero uma marmita"},
        ],
        menu=[{"category": "Marmitas", "items": [{"id": "item-1", "name": "Frango", "price_cents": 2200}]}],
    )
    assert "*Marmitas*" in result["body"]
    assert result["items"] == ["item-1"]
    assert result["model"] == "deepseek-chat"
    conn.close()


def test_retorno_pos_cancelamento_usa_contexto_do_cliente(monkeypatch) -> None:
    captured = {}
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": (
                "Oi, Thalita! Que bom te ver de novo. Espero que desta vez você "
                "aproveite nossa deliciosa comida. O que você quer pedir hoje?"
            ),
            "items": [],
        },
        ensure_ascii=False,
    )

    def fake_post(base_url, api_key, payload, timeout=45):
        captured.update(json.loads(payload["messages"][1]["content"]))
        return {"choices": [{"message": {"content": content}}]}

    monkeypatch.setattr(deepseek, "_post", fake_post)
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[
            {"direction": "out", "body": "Pedido cancelado."},
            {"direction": "in", "body": "Não"},
            {"direction": "in", "body": "Oi, boa noite"},
        ],
        order=None,
        customer_context={
            "ultimo_pedido_cancelado": {"itens": [{"nome": "Marmita", "qtd": 1}]}
        },
        reopening=True,
    )
    assert captured["retorno_pos_cancelamento"] is True
    assert (
        captured["contexto_cliente"]["ultimo_pedido_cancelado"]["itens"][0]["nome"]
        == "Marmita"
    )
    assert "deliciosa comida" in result["body"]
    assert "pedir" in result["body"]
    conn.close()


def test_sugestao_com_preco_soma_combinacao(monkeypatch) -> None:
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": (
                "Total da combinação: R$ 17,00 (estimativa até fechar o pedido). "
                "Quer seguir com essa opção?"
            ),
            "items": [],
        },
        ensure_ascii=False,
    )
    captured = {}

    def fake_post(base_url, api_key, payload, timeout=45):
        captured.update(json.loads(payload["messages"][1]["content"]))
        return {"choices": [{"message": {"content": content}}]}

    monkeypatch.setattr(deepseek, "_post", fake_post)
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "sim, ficaria quanto?"}],
        order=None,
        asking_price=True,
    )
    assert captured["perguntou_preco"] is True
    assert "Total da combinação: R$ 17,00" in result["body"]
    conn.close()


def test_nao_confirma_pagamento_sem_materialidade(monkeypatch) -> None:
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": "Pagamento confirmado! Obrigado, Thalita.",
            "items": [],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "já paguei"}],
        order={"status": "awaiting_payment", "pagamento": "pending", "total": "R$ 22,00"},
        payment_mode="mercadopago",
        pix_key="21973653325",
    )
    body = result["body"].lower()
    assert "pagamento confirmado" not in body
    assert "ainda estou confirmando" in body
    conn.close()


def test_entrega_pendente_nao_diz_que_esta_na_cozinha(monkeypatch) -> None:
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": (
                "Total: R$ 17,00. O pagamento é na entrega. "
                "Seu pedido está na fila da cozinha; chega rapidinho. "
                "*Pix:* 21973653325\nA confirmação é automática; eu te aviso."
            ),
            "items": [],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "Entregador"}],
        order={
            "status": "awaiting_payment",
            "forma_pagamento": "cash",
            "entrega_pendente": True,
            "total": "R$ 17,00",
        },
        payment_mode="mercadopago",
        pix_key="21973653325",
    )
    body = result["body"]
    assert "fila da cozinha" not in body
    assert "Pix" not in body
    assert "endere" in body.lower()
    conn.close()


def test_sugestao_envia_restricao_para_llm(monkeypatch) -> None:
    captured = {}
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": "Sugiro arroz, feijão, purê e legumes, sem a proteína. Quer?",
            "items": [],
        },
        ensure_ascii=False,
    )

    def fake_post(base_url, api_key, payload, timeout=45):
        captured.update(json.loads(payload["messages"][1]["content"]))
        return {"choices": [{"message": {"content": content}}]}

    monkeypatch.setattr(deepseek, "_post", fake_post)
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "o que sugere sem carne para criança"}],
        restriction="sem_carne",
        for_children=True,
    )
    assert captured["restricao_alimentar"] == "sem_carne"
    assert captured["para_crianca"] is True
    assert "sem a proteína" in result["body"]
    conn.close()


def test_resposta_sem_desconto_nao_fala_de_desconto(monkeypatch) -> None:
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": (
                "Total: R$ 22,00.\n"
                "Apliquei um desconto de R$ 5,00 para você."
            ),
            "items": [],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "quanto ficou?"}],
        order={
            "status": "awaiting_payment",
            "pagamento": "pending",
            "total": "R$ 22,00",
            "desconto_aplicado": None,
            "forma_pagamento": "cash",
        },
    )
    assert "desconto" not in result["body"].lower()
    assert "R$ 22,00" in result["body"]

    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": (
                "Total: R$ 17,00. Seu pedido era R$ 22,00; "
                "com o desconto de R$ 5,00 ficou R$ 17,00."
            ),
            "items": [],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    kept = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "quanto ficou?"}],
        order={
            "status": "awaiting_payment",
            "pagamento": "pending",
            "total": "R$ 17,00",
            "desconto_aplicado": "R$ 5,00",
            "forma_pagamento": "cash",
        },
    )
    assert "desconto" in kept["body"].lower()
    conn.close()


def test_status_message_usa_contexto_e_varia(monkeypatch) -> None:
    captured = {}
    content = json.dumps(
        {
            "body": (
                "Sua comida já está no fogo, Thalita. "
                "Deve chegar em cerca de 30 minutos."
            )
        },
        ensure_ascii=False,
    )

    def fake_post(base_url, api_key, payload, timeout=45):
        captured.update(json.loads(payload["messages"][1]["content"]))
        return {"choices": [{"message": {"content": content}}]}

    monkeypatch.setattr(deepseek, "_post", fake_post)
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    body = deepseek.suggest_status_message(
        settings,
        "sk-test",
        customer_name="Thalita",
        status="em preparo",
        items=["Extra de arroz"],
        remaining_minutes=30,
        total="R$ 22,00",
        payment_method="cash",
        fulfillment="delivery",
    )
    assert captured["status"] == "em preparo"
    assert captured["tempo_restante_minutos"] == 30
    assert "30 minutos" in body
    assert "chega rapidinho" not in body.lower()
    conn.close()


def test_status_message_rejeita_frase_repetida(monkeypatch) -> None:
    content = json.dumps(
        {"body": "Seu pedido está pronto. Chega rapidinho."},
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    try:
        deepseek.suggest_status_message(
            settings,
            "sk-test",
            customer_name="Thalita",
            status="pronto",
        )
    except deepseek.AIError:
        pass
    else:
        raise AssertionError("deveria rejeitar a expressão repetida")
    conn.close()


def test_resposta_de_acesso_cita_total_com_taxa(monkeypatch) -> None:
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": "Entendi, Thalita! Anotei que não é para subir, só entregar na portaria.",
            "items": [],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "Não é pra subir"}],
        order={
            "status": "dispatched",
            "pagamento": "pending",
            "total": "R$ 35,00",
            "subtotal": "R$ 30,00",
            "taxa_entrega": "R$ 5,00",
            "fulfillment": "delivery",
            "forma_pagamento": "cash",
        },
    )
    body = result["body"]
    assert "taxa de entrega" in body.lower()
    assert "R$ 35,00" in body
    conn.close()


def test_sugestao_bloqueia_fornecedor(monkeypatch) -> None:
    content = json.dumps(
        {
            "should_reply": False,
            "contact_kind": "supplier",
            "reason": "Conversa com fornecedor, não é pedido de cliente.",
            "body": "",
            "items": [],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Fornecedor",
        messages=[{"direction": "in", "body": "Segue o boleto da mercadoria"}],
    )
    assert result["should_reply"] is False
    assert result["body"] == ""
    assert result["contact_kind"] == "supplier"
    assert "fornecedor" in result["reason"]
    conn.close()


def test_sugestao_aceita_texto_sem_json(monkeypatch) -> None:
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": "Pode me dizer o que você quer?"}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "Oi"}],
    )
    assert result["body"] == "Pode me dizer o que você quer?"
    assert result["items"] == []
    conn.close()


def test_sugestao_entrega_nao_pede_comprovante(monkeypatch) -> None:
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": "Pode me enviar o comprovante?",
            "items": [],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[
            {"direction": "out", "body": "Pode pagar ao entregador."},
            {"direction": "in", "body": "Tudo bem"},
        ],
        payment_mode="mercadopago",
        pix_key="21973653325",
    )
    body = result["body"].lower()
    assert "comprovante" not in body
    assert "entregador" in body
    assert "cozinha" in body
    assert "21973653325" not in body
    conn.close()


def test_sugestao_mp_envia_pix_e_nao_pede_comprovante(monkeypatch) -> None:
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": "Pode me enviar o comprovante do Pix?",
            "items": [],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "Fiz o pix"}],
        payment_mode="mercadopago",
        pix_key="21973653325",
    )
    body = result["body"]
    assert "comprovante" not in body.lower()
    assert "21973653325" in body
    assert "automática" in body.lower()
    conn.close()


def test_sugestao_manual_mantem_pedido_de_comprovante(monkeypatch) -> None:
    content = json.dumps(
        {
            "should_reply": True,
            "contact_kind": "customer",
            "body": "Pode me enviar o comprovante?",
            "items": [],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    result = deepseek.suggest_reply(
        settings,
        "sk-test",
        contact_name="Thalita",
        messages=[{"direction": "in", "body": "Fiz o pix"}],
        payment_mode="manual",
        pix_key="21973653325",
    )
    assert "comprovante" in result["body"].lower()
    conn.close()


def test_resposta_com_cerca_json(monkeypatch) -> None:
    content = '```json\n{"items":[{"id":"x","kind":"greeting","sentiment":"neutral","summary":"Oi","needs_attention":false,"confidence":0.7}]}\n```'
    monkeypatch.setattr(
        deepseek,
        "_post",
        lambda *args, **kwargs: {"choices": [{"message": {"content": content}}]},
    )
    conn = make_test_db()
    settings = ai_settings.update(
        conn, enabled=True, api_key="sk-test-1234567890"
    )
    result = deepseek.classify(settings, "sk-test", [{"id": "x", "direction": "in", "body": "Oi"}])
    assert result["x"]["kind"] == "greeting"
    conn.close()
