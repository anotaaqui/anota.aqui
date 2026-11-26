import os
import tempfile
import time

from anota_core.ai import settings as ai_settings
from anota_core.customers import payment_methods
from anota_core.db import make_test_db, migrate, open_db
from anota_core.orders.repo import create_order
from anota_core.outbox import repo as outbox
from anota_core.outbox.repo import ensure_customer
from anota_core.payments.settings import set_pix_key
from anota_core.whatsapp import auto_reply, composer, contacts, flow
from anota_core.whatsapp import settings as auto_settings


def setup():
    conn = make_test_db()
    now = int(time.time() * 1000)
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES ('thr_auto', ?, ?, ?, ?, ?)""",
        (customer["id"], "+5511999990000", now, now, now),
    )
    conn.execute(
        """INSERT INTO categories
           (id, name, slug, sort, active, created_at, updated_at)
           VALUES ('cat_1', 'Pratos', 'pratos', 0, 1, ?, ?)""",
        (now, now),
    )
    conn.execute(
        """INSERT INTO items
           (id, category_id, name, description, price_cents, station_id, active, sort, created_at, updated_at)
           VALUES ('it_1', 'cat_1', 'Frango à Milanesa', 'Com arroz e feijão', 2400, NULL, 1, 0, ?, ?)""",
        (now, now),
    )
    conn.commit()
    return conn, customer


def test_configuracao_desligada_por_padrao_e_modos() -> None:
    conn, _ = setup()
    assert auto_settings.snapshot(conn) == {"enabled": False, "mode": "heuristic"}
    auto_settings.set_auto_reply(conn, enabled=True, mode="llm")
    assert auto_settings.snapshot(conn) == {"enabled": True, "mode": "llm"}
    auto_settings.set_auto_reply(conn, enabled=False, mode="invalido")
    assert auto_settings.snapshot(conn) == {"enabled": False, "mode": "heuristic"}
    conn.close()


def test_classifica_pedido_saudacao_pagamento_e_outros() -> None:
    assert auto_reply.classify("cancela o pedido")["kind"] == "cancellation"
    assert auto_reply.classify("bom dia")["kind"] == "greeting"
    assert auto_reply.classify("bom dia, quero uma marmita")["kind"] == "order"
    assert auto_reply.classify("quero duas marmitas")["kind"] == "order"
    assert auto_reply.classify("vou pagar no pix")["kind"] == "payment"
    assert auto_reply.classify("veio errado e frio")["kind"] == "complaint"
    assert auto_reply.classify("obrigado")["kind"] == "thanks"
    assert auto_reply.classify("xyz") == {
        "kind": "other",
        "should_reply": False,
        "text": "xyz",
    }
    conn, _ = setup()
    city = auto_reply.classify("qual o horário?")
    assert city["kind"] == "question"
    conn.close()


def test_resposta_heuristica_usa_cardapio_e_pedido() -> None:
    conn, customer = setup()
    greeting = auto_reply.heuristic_reply(
        conn, customer, "bom dia", "greeting"
    )
    assert greeting.startswith("Olá, Joao!")

    menu = auto_reply.heuristic_reply(conn, customer, "qual o cardápio?", "order")
    assert "Frango à Milanesa" in menu
    assert "R$ 24,00" in menu

    set_pix_key(conn, "21973653325")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Frango à Milanesa", "unit_price_cents": 2400, "qty": 1}],
    )
    conn.execute(
        "UPDATE orders SET payment_method = 'pix_static', total_cents = 2400 WHERE id = ?",
        (order["id"],),
    )
    payment = auto_reply.heuristic_reply(
        conn, customer, "vou pagar no pix", "payment"
    )
    assert "R$ 24,00" in payment
    assert "21973653325" in payment
    conn.close()


def test_nao_responde_marketing_ou_automacao(monkeypatch) -> None:
    conn, customer = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="heuristic")
    sent = []
    monkeypatch.setattr(
        composer,
        "auto_reply_job",
        lambda body, **kwargs: sent.append(body) or {"sent": True},
    )
    promo = (
        "Sua Nio Fibra com benefício de Internet Móvel 5G. Tudo certo por aí? "
        "Que tal atualizar seu plano? Clique abaixo para atualizar seu plano!"
    )
    body, kind = auto_reply.generate(conn, "thr_auto", promo, mode="heuristic")
    assert body is None
    assert kind == "other"
    assert auto_reply._process(conn, "thr_auto", "msg_promo", promo) is None
    assert sent == []

    bot = "Humm... não consegui entender! Por favor escolha um dos botões abaixo."
    assert auto_reply._process(conn, "thr_auto", "msg_bot", bot) is None
    assert sent == []

    log = conn.execute(
        "SELECT status FROM auto_reply_log WHERE message_id = 'msg_promo'"
    ).fetchone()
    assert log["status"] == "skipped"
    conn.close()


def test_acesso_curto_e_servico() -> None:
    assert auto_reply.classify("2 andar escada")["kind"] == "question"
    assert auto_reply.classify("Não é pra subir")["kind"] == "question"
    assert auto_reply.classify("escada")["kind"] == "question"
    assert auto_reply.classify("elevador")["kind"] == "question"


def test_resposta_curta_de_referencia_continua(monkeypatch) -> None:
    conn, customer = setup()
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 2000, "qty": 1}],
    )
    conn.execute(
        "UPDATE orders SET fulfillment = 'delivery', address_pending = 1 WHERE id = ?",
        (order["id"],),
    )
    now = int(time.time() * 1000)
    conn.execute(
        """INSERT INTO whatsapp_messages
           (id, thread_id, customer_id, direction, author, body, sent_at, created_at)
           VALUES ('msg_ask_ref', 'thr_auto', ?, 'out', 'atendente',
                   'Qual o ponto de referência do endereço?', ?, ?)""",
        (customer["id"], now, now),
    )
    monkeypatch.setattr(
        auto_reply,
        "_llm_reply",
        lambda *args, **kwargs: (
            "Anotei a referência: Clubinho Bar. Seu pedido já está com a cozinha."
        ),
    )
    body, kind = auto_reply.generate(
        conn, "thr_auto", "Clubinho Bar", mode="llm"
    )
    assert kind == "question"
    assert body is not None
    assert "Clubinho Bar" in body
    conn.close()


def test_sugestao_para_crianca_e_consulta() -> None:
    message = "O que você me sugere para criança que não come carne"
    assert auto_reply.classify(message)["kind"] == "question"
    assert auto_reply.classify(message)["should_reply"] is True
    assert auto_reply._is_consultation("pode tirar a proteína do prato?")
    assert auto_reply.classify("pode tirar a proteína do prato?")["kind"] in (
        "order",
        "question",
    )
    assert auto_reply.classify("quais as opções sem carne")["kind"] == "question"


def test_sugestao_sem_carne_usa_cardapio() -> None:
    conn, customer = setup()
    body = auto_reply.heuristic_reply(
        conn,
        customer,
        "o que sugere para criança que não come carne?",
        "question",
    )
    assert "sem a proteína" in body
    assert "cozinha confirma" in body
    assert body.endswith("uma dessas opções?")
    conn.close()


def test_pergunta_existente_nao_recebe_outra() -> None:
    text = "Quer seguir com essa opção?"
    assert auto_reply._ensure_order_question(text, "order") == text
    assert auto_reply._asking_price("Sim, ficaria quanto ?") is True
    assert auto_reply._asking_price("bom dia") is False
    assert auto_reply._mentions_meat("Extra de 3 unidades de parmegiana")
    assert auto_reply._mentions_meat("Frango à milanesa")


def test_sugestao_sem_carne_bloqueia_carne_da_llm(monkeypatch) -> None:
    conn, _ = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="llm")
    captured = {}

    def fake_llm(conn, thread_id, customer, **kwargs):
        captured.update(kwargs)
        return "Sugiro Frango à Milanesa sem a carne."

    monkeypatch.setattr(auto_reply, "_llm_reply", fake_llm)
    body, kind = auto_reply.generate(
        conn,
        "thr_auto",
        "o que sugere sem carne para criança",
        mode="llm",
    )
    assert kind in ("order", "question")
    assert captured["restriction"] == "sem_carne"
    assert captured["for_children"] is True
    assert "Frango" not in body
    assert "sem a proteína" in body
    assert "cozinha confirma" in body
    conn.close()


def test_processa_sugestao_para_crianca(monkeypatch) -> None:
    conn, _ = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="heuristic")
    sent = []
    monkeypatch.setattr(
        composer,
        "auto_reply_job",
        lambda body, **kwargs: sent.append(body) or {"sent": True},
    )
    result = auto_reply._process(
        conn,
        "thr_auto",
        "msg_sugestao",
        "O que você me sugere para criança que não come carne",
    )
    assert result is not None
    assert result["kind"] == "question"
    assert "sem a proteína" in sent[0]
    conn.close()


def _inbound(conn, message_id, body, customer_id, at=None, thread="thr_auto"):
    stamp = at or int(time.time() * 1000)
    conn.execute(
        """INSERT INTO whatsapp_messages
           (id, thread_id, customer_id, direction, author, body, sent_at, created_at)
           VALUES (?, ?, ?, 'in', 'Joao', ?, ?, ?)""",
        (message_id, thread, customer_id, body, stamp, stamp),
    )
    return stamp


def _log(conn, message_id, status, created_at, thread="thr_auto"):
    conn.execute(
        """INSERT INTO auto_reply_log
           (message_id, thread_id, mode, status, created_at)
           VALUES (?, ?, 'heuristic', ?, ?)""",
        (message_id, thread, status, created_at),
    )


def test_supervisor_pega_mensagem_sem_resposta() -> None:
    conn, customer = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="heuristic")
    _inbound(conn, "msg_sem_log", "bom dia", customer["id"])
    claimed = auto_reply.claim_unanswered(conn)
    assert [item["id"] for item in claimed] == ["msg_sem_log"]
    assert claimed[0]["log_status"] == "missing"
    conn.close()


def test_supervisor_ignora_respondida_e_fila_recente() -> None:
    conn, customer = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="heuristic")
    now = int(time.time() * 1000)
    _inbound(conn, "msg_ok", "bom dia", customer["id"], now)
    _log(conn, "msg_ok", "sent", now)
    assert auto_reply.claim_unanswered(conn) == []

    conn.execute("DELETE FROM whatsapp_messages WHERE id = 'msg_ok'")
    _inbound(conn, "msg_fila", "bom dia", customer["id"], now)
    _log(conn, "msg_fila", "queued", now)
    assert auto_reply.claim_unanswered(conn) == []
    conn.close()


def test_supervisor_retoma_fila_travada() -> None:
    conn, customer = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="heuristic")
    now = int(time.time() * 1000)
    _inbound(conn, "msg_travada", "bom dia", customer["id"], now)
    _log(conn, "msg_travada", "queued", now - 120_000)
    claimed = auto_reply.claim_unanswered(conn)
    assert [item["id"] for item in claimed] == ["msg_travada"]
    status = conn.execute(
        "SELECT status FROM auto_reply_log WHERE message_id = 'msg_travada'"
    ).fetchone()["status"]
    assert status == "error"
    conn.close()


def test_supervisor_respeita_encerrado_fornecedor_e_desligado() -> None:
    conn, customer = setup()
    now = int(time.time() * 1000)
    auto_settings.set_auto_reply(conn, enabled=True, mode="heuristic")
    _inbound(conn, "msg_encerrada", "xyz", customer["id"], now)
    flow.close(conn, "thr_auto")
    assert auto_reply.claim_unanswered(conn) == []
    conn.execute("DELETE FROM whatsapp_messages WHERE id = 'msg_encerrada'")

    _inbound(conn, "msg_saudacao", "oi", customer["id"], now)
    claimed = auto_reply.claim_unanswered(conn)
    assert [item["id"] for item in claimed] == ["msg_saudacao"]

    contacts.set_kind(conn, customer["id"], "supplier")
    assert auto_reply.claim_unanswered(conn) == []

    contacts.set_kind(conn, customer["id"], "customer")
    auto_settings.set_auto_reply(conn, enabled=False, mode="heuristic")
    assert auto_reply.claim_unanswered(conn) == []
    conn.close()


def test_restricao_segue_a_conversa(monkeypatch) -> None:
    conn, customer = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="llm")
    now = int(time.time() * 1000)
    _inbound(
        conn,
        "msg_restricao",
        "o que sugere para criança que não come carne",
        customer["id"],
        now - 60_000,
    )
    _inbound(conn, "msg_quero", "quero sim", customer["id"], now)
    captured = {}

    def fake_llm(*args, **kwargs):
        captured.update(kwargs)
        return "Claro! Monto com arroz, feijão, legumes e purê, sem a proteína."

    monkeypatch.setattr(auto_reply, "_llm_reply", fake_llm)
    body, kind = auto_reply.generate(conn, "thr_auto", "quero sim", mode="llm")
    assert kind == "order"
    assert captured["restriction"] == "sem_carne"
    assert captured["for_children"] is True
    assert body and "sem a proteína" in body
    conn.close()


def test_reprocessa_mensagem_ignorada(monkeypatch) -> None:
    conn, _ = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="heuristic")
    sent = []
    monkeypatch.setattr(
        composer,
        "auto_reply_job",
        lambda body, **kwargs: sent.append(body) or {"sent": True},
    )
    assert auto_reply._process(conn, "thr_auto", "msg_retry", "xyz") is None
    result = auto_reply._process(conn, "thr_auto", "msg_retry", "bom dia")
    assert result is not None
    assert sent and sent[0].startswith("Olá, Joao!")
    log = conn.execute(
        "SELECT status FROM auto_reply_log WHERE message_id = 'msg_retry'"
    ).fetchone()
    assert log["status"] == "sent"
    conn.close()


def test_modo_llm_nao_responde_fora_do_atendimento(monkeypatch) -> None:
    conn, _ = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="llm")
    ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    sent = []
    monkeypatch.setattr(
        composer,
        "auto_reply_job",
        lambda body, **kwargs: sent.append(body) or {"sent": True},
    )
    monkeypatch.setattr(
        auto_reply,
        "_llm_reply",
        lambda *args, **kwargs: "Consigo adaptar sim, sem problema.",
    )
    result = auto_reply._process(conn, "thr_auto", "msg_livre", "sera que rola")
    assert result is None
    assert sent == []
    conn.close()


def test_processa_uma_vez_e_respeita_fornecedor(monkeypatch) -> None:
    conn, customer = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="heuristic")
    sent = []

    def fake_send(body, *, phone=None, expected_name=None, timeout=60):
        sent.append((body, phone, expected_name))
        return {"sent": True}

    monkeypatch.setattr(composer, "auto_reply_job", fake_send)
    result = auto_reply._process(conn, "thr_auto", "msg_1", "bom dia")
    assert result is not None
    assert result["sent"] is True
    assert sent and sent[0][0].startswith("Olá, Joao!")
    log = conn.execute(
        "SELECT status, kind, body FROM auto_reply_log WHERE message_id = 'msg_1'"
    ).fetchone()
    assert log["status"] == "sent"
    assert log["kind"] == "greeting"
    assert "Olá" in log["body"]

    assert auto_reply._process(conn, "thr_auto", "msg_1", "bom dia") is None
    assert len(sent) == 1

    contacts.set_kind(conn, customer["id"], "supplier")
    assert auto_reply._process(conn, "thr_auto", "msg_2", "quero uma marmita") is None
    conn.close()


def test_envia_aviso_de_status_da_fila(monkeypatch) -> None:
    path = tempfile.mktemp(suffix=".sqlite")
    conn = open_db(path)
    migrate(conn)
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 2000, "qty": 1}],
    )
    item = outbox.enqueue(
        conn,
        theme="producao",
        customer_id=customer["id"],
        order_id=order["id"],
        body="Seu pedido está em preparo. Chega rapidinho.",
        event_key="in_production",
        actor="system",
    )
    auto_settings.set_auto_reply(conn, enabled=True, mode="heuristic")
    conn.close()

    sent = []
    monkeypatch.setattr(
        composer,
        "update_job",
        lambda body, **kwargs: sent.append((body, kwargs)) or {"sent": True},
    )
    composer.mark_reader(True)
    try:
        auto_reply._update_worker(path, item["id"])
    finally:
        composer.mark_reader(False)

    check = open_db(path)
    row = check.execute(
        "SELECT status, sent_evidence FROM outbox_items WHERE id = ?", (item["id"],)
    ).fetchone()
    assert row["status"] == "sent"
    assert row["sent_evidence"] == "observed"
    assert sent and sent[0][0].startswith("Seu pedido está em preparo")
    check.close()
    try:
        os.unlink(path)
    except OSError:
        pass


def test_saudacao_pergunta_o_pedido(monkeypatch) -> None:
    conn, customer = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="llm")
    monkeypatch.setattr(
        auto_reply,
        "_llm_reply",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("LLM não deveria rodar")),
    )
    body, kind = auto_reply.generate(conn, "thr_auto", "boa tarde", mode="llm")
    assert kind == "greeting"
    assert body == "Olá, Joao! O que você quer pedir hoje?"
    conn.close()


def test_cardapio_termina_perguntando_o_pedido(monkeypatch) -> None:
    conn, customer = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="llm")
    monkeypatch.setattr(
        auto_reply,
        "_llm_reply",
        lambda *args, **kwargs: "Temos Frango à Milanesa R$ 24,00 e Coca-Cola R$ 6,90.",
    )
    body, kind = auto_reply.generate(
        conn, "thr_auto", "o que tem para almoçar?", mode="llm"
    )
    assert kind == "order"
    assert body.endswith("O que você quer pedir?")
    conn.close()


def test_sem_pedido_nao_confirma_endereco(monkeypatch) -> None:
    conn, customer = setup()
    ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")
    monkeypatch.setattr(
        auto_reply.ai_deepseek,
        "suggest_reply",
        lambda *args, **kwargs: {
            "should_reply": True,
            "contact_kind": "customer",
            "body": "Anotei seu endereço. É para subir?",
        },
    )
    assert auto_reply._llm_reply(conn, "thr_auto", customer) is None
    conn.close()


def test_modo_llm_usa_resposta_do_modelo(monkeypatch) -> None:
    conn, customer = setup()
    auto_settings.set_auto_reply(conn, enabled=True, mode="llm")
    monkeypatch.setattr(
        auto_reply, "_llm_reply", lambda *args, **kwargs: "Resposta do modelo"
    )
    captured = []
    monkeypatch.setattr(
        composer,
        "auto_reply_job",
        lambda body, **kwargs: captured.append(body) or {"sent": True},
    )
    result = auto_reply._process(conn, "thr_auto", "msg_llm", "quero pedir")
    assert result is not None
    assert captured and captured[0].startswith("Resposta do modelo")
    conn.close()
