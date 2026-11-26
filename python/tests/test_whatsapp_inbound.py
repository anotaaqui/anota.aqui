from anota_core.db import make_test_db
from anota_core.whatsapp import inbound


def payload() -> dict:
    return {
        "contact": {"name": "Maria Souza", "phone": "5521988881111"},
        "messages": [
            {
                "wa_id": "w1",
                "direction": "in",
                "body": "Oi, bom dia!",
                "author": "Maria",
                "time": "10:00",
                "date": "26/11/2026",
            },
            {
                "wa_id": "w2",
                "direction": "in",
                "body": "Quero uma marmita de frango",
                "author": "Maria",
                "time": "10:01",
                "date": "26/11/2026",
            },
            {
                "wa_id": "w3",
                "direction": "in",
                "body": "Fiz o pix de 22,00",
                "author": "Maria",
                "time": "10:02",
                "date": "26/11/2026",
            },
            {
                "wa_id": "w4",
                "direction": "in",
                "body": "Faltou o arroz",
                "author": "Maria",
                "time": "10:30",
                "date": "26/11/2026",
            },
            {
                "wa_id": "w5",
                "direction": "out",
                "body": "Vou verificar e te aviso",
                "author": "atendente",
                "time": "10:31",
                "date": "26/11/2026",
            },
        ],
    }


def test_classificacao_por_regras() -> None:
    assert inbound.classify("Fiz o pix agora")["kind"] == "payment"
    assert inbound.classify("Quero uma marmita")["kind"] == "order"
    assert inbound.classify("Qual o horário de vocês?")["kind"] == "question"
    assert inbound.classify("Faltou o arroz")["kind"] == "complaint"
    assert inbound.classify("Oi, tudo bem?")["kind"] == "greeting"
    assert inbound.classify("Faltou o arroz")["needs_attention"] == 1
    assert inbound.classify("Obrigado!")["sentiment"] == "positive"
    assert inbound.classify("Fiz o pix")["needs_attention"] == 1
    assert inbound.classify("Fiz o pix", "out")["needs_attention"] == 0


def test_ingest_cria_conversa_e_classifica() -> None:
    conn = make_test_db()
    result = inbound.ingest(conn, payload())
    assert result["stored"] == 5
    assert result["thread"]["customer"] == "Maria Souza"
    assert result["thread"]["phone"] == "+5521988881111"

    kinds = {
        row["body"]: row["kind"]
        for row in conn.execute("SELECT body, kind FROM whatsapp_messages")
    }
    assert kinds["Oi, bom dia!"] == "greeting"
    assert kinds["Quero uma marmita de frango"] == "order"
    assert kinds["Fiz o pix de 22,00"] == "payment"
    assert kinds["Faltou o arroz"] == "complaint"

    again = inbound.ingest(conn, payload())
    assert again["stored"] == 0
    assert again["skipped"] == 5
    assert conn.execute("SELECT COUNT(*) AS n FROM whatsapp_messages").fetchone()["n"] == 5
    conn.close()


def test_visao_agregada() -> None:
    conn = make_test_db()
    inbound.ingest(conn, payload())
    data = inbound.overview(conn)
    assert len(data["threads"]) == 1
    thread = data["threads"][0]
    assert thread["count"] == 5
    assert thread["attention"] >= 1
    assert thread["messages"][-1]["body"] == "Vou verificar e te aviso"
    assert data["stats"]["inbound"] == 4
    assert data["stats"]["by_kind"]["order"] == 1
    assert data["stats"]["by_kind"]["complaint"] == 1
    conn.close()
