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


def test_ativar_sem_chave_falha() -> None:
    conn = make_test_db()
    try:
        ai_settings.update(conn, enabled=True)
    except ai_settings.AIError:
        pass
    else:
        raise AssertionError("deveria exigir chave")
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
