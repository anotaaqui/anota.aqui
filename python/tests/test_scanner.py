from anota_core.whatsapp import composer, scanner


def reset():
    scanner._HANDLED.clear()


def test_unread_chats_extrai_coordenadas() -> None:
    reset()

    def evaluate(script):
        assert script == scanner.UNREAD_SCRIPT
        return [
            {"name": "Thalita", "phone": "+55 21 98031-2450", "x": 120, "y": 200},
            {"name": "Sem telefone", "phone": "", "x": 120, "y": 260},
            {"name": "", "phone": "123", "x": 120, "y": 300},
        ]

    chats = scanner.unread_chats(evaluate)
    assert chats == [
        {"name": "Thalita", "phone": "5521980312450", "x": 120, "y": 200},
        {"name": "Sem telefone", "phone": "", "x": 120, "y": 260},
    ]


def test_click_usa_acao_de_ponteiro() -> None:
    captured = []
    scanner.click_at(captured.append, 42, 84)
    action = captured[0][0]
    assert action["type"] == "pointer"
    move = action["actions"][0]
    assert move == {"type": "pointerMove", "x": 42, "y": 84, "origin": "viewport"}
    assert [item["type"] for item in action["actions"][1:]] == ["pointerDown", "pointerUp"]


def test_scan_abre_conversa_nao_lida_e_processa(monkeypatch) -> None:
    reset()
    clicks = []
    handled = []
    waited = []

    def evaluate(script):
        if script == scanner.UNREAD_SCRIPT:
            return [{"name": "Thalita", "phone": "5521980312450", "x": 120, "y": 200}]
        if script == composer.INSPECT_SCRIPT:
            return {
                "main": False,
                "composer": False,
                "name": "",
                "phone": "",
                "text": "",
            }
        return None

    monkeypatch.setattr(
        composer,
        "_wait_chat",
        lambda evaluate, digits, name, timeout=20: {
            "main": True,
            "composer": True,
            "phone": digits,
            "name": name,
            "text": "",
        },
    )
    monkeypatch.setattr(scanner, "click_at", lambda perform, x, y: clicks.append((x, y)))

    def handle(payload):
        handled.append(payload)
        return {"stored_messages": [{"id": "msg_1", "direction": "in", "body": "oi"}]}

    opened = scanner.scan_once(
        evaluate,
        lambda target: None,
        lambda actions: None,
        lambda: None,
        read_payload=lambda: {"messages": [{"direction": "in", "body": "oi"}]},
        handle_payload=handle,
        wait_reply=lambda chat, outcome: waited.append((chat["phone"], outcome)),
    )
    assert opened == 1
    assert clicks == [(120, 200)]
    assert handled and handled[0]["messages"][0]["body"] == "oi"
    assert waited and waited[0][0] == "5521980312450"
    assert waited[0][1]["stored_messages"][0]["id"] == "msg_1"


def test_scan_nao_interrompe_campo_com_texto(monkeypatch) -> None:
    reset()
    calls = []

    def evaluate(script):
        calls.append(script)
        return {
            "main": True,
            "composer": True,
            "name": "Thalita",
            "phone": "5521980312450",
            "text": "rascunho",
        }

    opened = scanner.scan_once(
        evaluate,
        lambda target: None,
        lambda actions: None,
        lambda: None,
        read_payload=lambda: {"messages": []},
        handle_payload=lambda payload: None,
    )
    assert opened == 0
    assert calls == [composer.INSPECT_SCRIPT]


def test_open_by_phone_usa_url_quando_linha_nao_aparece(monkeypatch) -> None:
    reset()
    navigated = []

    def evaluate(script):
        if script == composer.INSPECT_SCRIPT:
            return {"main": False, "composer": False, "name": "", "phone": "", "text": ""}
        return None

    monkeypatch.setattr(
        composer,
        "_wait_chat",
        lambda evaluate, digits, name, timeout=20: {"main": True, "phone": digits, "name": name},
    )
    result = scanner.open_by_phone(
        evaluate,
        lambda actions: None,
        navigated.append,
        "5521980312450",
        "Thalita",
    )
    assert result is not None
    assert result["main"] is True
    assert navigated == ["https://web.whatsapp.com/send?phone=5521980312450"]
