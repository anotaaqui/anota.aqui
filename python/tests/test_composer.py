from anota_core.whatsapp import composer


def test_compara_nomes_com_acento_e_emoji() -> None:
    assert composer._same_name("Thalita Linda", "thalita linda")
    assert composer._same_name("Thalita Linda😃", "Thalita Linda")
    assert composer._same_name("João", "Joao")
    assert not composer._same_name("Thalita", "Maria")


def test_digits_ignora_identificador_local() -> None:
    assert composer._digits("+55 21 98031-2450") == "5521980312450"
    assert composer._digits("web:3fcb9133810c") == ""
    assert composer._digits("123") == ""


def test_matches_prioriza_telefone() -> None:
    assert composer._matches({"name": "Outro", "phone": "5521980312450"}, "5521980312450", "Thalita")
    assert not composer._matches({"name": "Thalita", "phone": "5511999999999"}, "5521980312450", "Thalita")
    assert composer._matches({"name": "Thalita Linda", "phone": ""}, "", "Thalita Linda")
    assert composer._matches({"name": "5521 9803-12450", "phone": ""}, "5521980312450", "Thalita")


def test_fill_exige_leitor_bidi() -> None:
    composer.mark_reader(False)
    try:
        composer.fill("Oi")
    except composer.ComposerError as error:
        assert "offline" in str(error)
    else:
        raise AssertionError("deveria exigir a leitura BiDi ativa")


def test_paste_exige_leitor_bidi() -> None:
    composer.mark_reader(False)
    try:
        composer.paste()
    except composer.ComposerError as error:
        assert "offline" in str(error)
    else:
        raise AssertionError("deveria exigir a leitura BiDi ativa")


def test_fill_rejeita_mensagem_vazia() -> None:
    composer.mark_reader(True)
    try:
        composer.fill("   ")
    except composer.ComposerError as error:
        assert "vazia" in str(error)
    else:
        raise AssertionError("deveria rejeitar mensagem vazia")
    finally:
        composer.mark_reader(False)
