from anota_core.db import make_test_db
from anota_core.whatsapp import contacts, inbound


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


def test_ordem_usa_data_completa_nao_so_horario() -> None:
    conn = make_test_db()
    payload = {
        "contact": {"name": "Ordem", "phone": "5521999999999"},
        "messages": [
            {"wa_id": "o3", "direction": "in", "body": "hoje 12:39", "time": "12:39", "date": "26/11/2026"},
            {"wa_id": "o1", "direction": "in", "body": "ontem 14:50", "time": "14:50", "date": "25/11/2026"},
            {"wa_id": "o2", "direction": "in", "body": "hoje 12:38", "time": "12:38", "date": "26/11/2026"},
        ],
    }
    inbound.ingest(conn, payload)
    data = inbound.overview(conn)
    bodies = [message["body"] for message in data["threads"][0]["messages"]]
    assert bodies == ["ontem 14:50", "hoje 12:38", "hoje 12:39"]
    conn.close()


def test_horario_sem_data_nao_vira_agora() -> None:
    conn = make_test_db()
    payload = {
        "contact": {"name": "Sem data", "phone": "5521977776666"},
        "messages": [
            {"wa_id": "s1", "direction": "in", "body": "mensagem antiga", "time": "12:37"},
        ],
    }
    inbound.ingest(conn, payload)
    assert inbound._parse_sent_at(None, "12:37", None) is None
    message = inbound.overview(conn)["threads"][0]["messages"][0]
    assert message["sent_at"] is None
    conn.close()


def test_horario_completo_substitui_data_errada() -> None:
    conn = make_test_db()
    contact = {"name": "Correcao", "phone": "5521966665555"}
    inbound.ingest(
        conn,
        {
            "contact": contact,
            "messages": [{"wa_id": "c1", "direction": "in", "body": "antiga", "time": "22:38"}],
        },
    )
    inbound.ingest(
        conn,
        {
            "contact": contact,
            "messages": [
                {
                    "wa_id": "c1",
                    "direction": "in",
                    "body": "antiga",
                    "time": "22:38",
                    "date": "25/11/2026",
                }
            ],
        },
    )
    message = inbound.overview(conn)["threads"][0]["messages"][0]
    assert message["sent_at"] is not None
    assert inbound.overview(conn)["threads"][0]["count"] == 1
    conn.close()


def test_telefone_descoberto_depois_adota_contato_temporario() -> None:
    conn = make_test_db()
    name = "Thalita Linda"
    inbound.ingest(
        conn,
        {
            "contact": {"name": name, "phone": ""},
            "messages": [{"wa_id": "p1", "direction": "in", "body": "Oi", "date": "26/11/2026", "time": "12:37"}],
        },
    )
    inbound.ingest(
        conn,
        {
            "contact": {"name": name, "phone": "5521980312450"},
            "messages": [{"wa_id": "p2", "direction": "in", "body": "Pedido", "date": "26/11/2026", "time": "12:38"}],
        },
    )
    data = inbound.overview(conn)
    assert len(data["threads"]) == 1
    thread = data["threads"][0]
    assert thread["phone"] == "+5521980312450"
    assert thread["customer"] == name
    assert thread["count"] == 2
    conn.close()


def test_tipo_de_contato_padrao_e_persistente() -> None:
    conn = make_test_db()
    assert contacts.get_kind(conn, "cus_x") == "unknown"
    assert contacts.set_kind(conn, "cus_x", "supplier") == "supplier"
    assert contacts.get_kind(conn, "cus_x") == "supplier"
    assert contacts.set_kind(conn, "cus_x", "unknown") == "unknown"
    assert contacts.get_kind(conn, "cus_x") == "unknown"
    try:
        contacts.set_kind(conn, "cus_x", "invalido")
    except contacts.ContactKindError:
        pass
    else:
        raise AssertionError("deveria recusar tipo inválido")
    conn.close()


def test_merge_junta_contato_web_ao_telefone_real() -> None:
    conn = make_test_db()
    now = 1_795_700_000_000
    conn.execute(
        "INSERT INTO customers (id, name, phone_e164, marketing_opt_in, created_at, updated_at) VALUES (?,?,?,?,?,?)",
        ("cus_real", "Thalita Linda", "+5521980312450", 0, now, now),
    )
    conn.execute(
        "INSERT INTO customers (id, name, phone_e164, marketing_opt_in, created_at, updated_at) VALUES (?,?,?,?,?,?)",
        ("cus_web", "Thalita Linda", "web:524b01caebe4", 0, now, now),
    )
    for thread_id, customer_id, phone in (
        ("thr_real", "cus_real", "+5521980312450"),
        ("thr_web", "cus_web", "web:524b01caebe4"),
    ):
        conn.execute(
            """INSERT INTO whatsapp_threads
               (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
               VALUES (?,?,?,?,?,?)""",
            (thread_id, customer_id, phone, now, now, now),
        )
    conn.execute(
        """INSERT INTO whatsapp_messages (id, thread_id, customer_id, direction, body, created_at)
           VALUES (?,?,?,?,?,?)""",
        ("msg_real", "thr_real", "cus_real", "in", "oi", now),
    )
    conn.execute(
        """INSERT INTO whatsapp_messages (id, thread_id, customer_id, direction, body, created_at)
           VALUES (?,?,?,?,?,?)""",
        ("msg_web", "thr_web", "cus_web", "in", "cardápio", now + 1),
    )
    assert inbound.merge_duplicates(conn) == 1
    customers = conn.execute("SELECT id FROM customers").fetchall()
    assert [row["id"] for row in customers] == ["cus_real"]
    threads = conn.execute("SELECT id FROM whatsapp_threads").fetchall()
    assert [row["id"] for row in threads] == ["thr_real"]
    messages = conn.execute("SELECT thread_id, customer_id FROM whatsapp_messages ORDER BY created_at").fetchall()
    assert [(row["thread_id"], row["customer_id"]) for row in messages] == [
        ("thr_real", "cus_real"),
        ("thr_real", "cus_real"),
    ]
    conn.close()


def test_sem_telefone_reaproveita_cliente_real_do_mesmo_nome() -> None:
    conn = make_test_db()
    now = 1_795_700_000_000
    conn.execute(
        "INSERT INTO customers (id, name, phone_e164, marketing_opt_in, created_at, updated_at) VALUES (?,?,?,?,?,?)",
        ("cus_real", "Thalita Linda", "+5521980312450", 0, now, now),
    )
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES (?,?,?,?,?,?)""",
        ("thr_real", "cus_real", "+5521980312450", now, now, now),
    )
    customer, thread = inbound._ensure_customer_thread(conn, {"name": "Thalita Linda", "phone": ""})
    assert customer["id"] == "cus_real"
    assert thread["id"] == "thr_real"
    assert conn.execute("SELECT COUNT(*) AS n FROM customers").fetchone()["n"] == 1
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
