from __future__ import annotations

from anota_core.whatsapp import supervisor


def message(direction: str, body: str, *, ident: str = "m1", sent_at: int = 1) -> dict:
    return {
        "id": ident,
        "direction": direction,
        "body": body,
        "sent_at": sent_at,
    }


def test_client_greeting_needs_reply() -> None:
    verdict = supervisor.classify([message("in", "Boa noite! Vocês estão abertos?")])
    assert verdict["status"] == "needs_reply"
    assert verdict["needs_reply"] is True


def test_client_order_needs_reply() -> None:
    verdict = supervisor.classify([message("in", "Quero 1 frango grelhado e 1 coca lata")])
    assert verdict["needs_reply"] is True


def test_client_thanks_is_closing() -> None:
    verdict = supervisor.classify([message("in", "Obrigado!")])
    assert verdict["status"] == "closing"
    assert verdict["needs_reply"] is False


def test_client_thanks_with_request_still_needs_reply() -> None:
    verdict = supervisor.classify(
        [message("in", "Obrigado, mas quero trocar o endereço de entrega")]
    )
    assert verdict["needs_reply"] is True


def test_attendant_last_is_waiting() -> None:
    verdict = supervisor.classify([message("out", "Seu pedido saiu para entrega.")])
    assert verdict["status"] == "waiting"
    assert verdict["needs_reply"] is False


def test_short_ok_is_closing() -> None:
    verdict = supervisor.classify([message("in", "Ok, combinado")])
    assert verdict["status"] == "closing"


def test_empty_thread() -> None:
    verdict = supervisor.classify([])
    assert verdict["status"] == "empty"
    assert verdict["needs_reply"] is False
