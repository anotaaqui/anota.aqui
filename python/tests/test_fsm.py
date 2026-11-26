import pytest

from anota_core.fsm import (
    OrderContext,
    OrderTransitionError,
    OrderStatus,
    assert_transition,
    can_transition,
    next_statuses,
)


def ctx(
    status: OrderStatus,
    actor: str = "human",
    payment: str = "confirmed",
) -> OrderContext:
    return OrderContext(status=status, payment_status=payment, actor=actor)  # type: ignore[arg-type]


def test_caminho_feliz() -> None:
    path: list[OrderStatus] = [
        "draft",
        "quoted",
        "awaiting_payment",
        "paid_confirmed",
        "dispatched",
        "in_production",
        "ready",
        "out_for_delivery",
        "delivered",
    ]
    for source, target in zip(path, path[1:]):
        assert can_transition(ctx(source), target).code == "ok", (source, target)


def test_retirada_no_balcao() -> None:
    assert can_transition(ctx("ready"), "picked_up").ok


def test_pulos_de_etapa() -> None:
    assert can_transition(ctx("draft"), "paid_confirmed").code == "invalid_transition"
    assert can_transition(ctx("quoted"), "dispatched").code == "invalid_transition"


@pytest.mark.parametrize(
    ("status", "target"),
    [
        ("awaiting_payment", "paid_confirmed"),
        ("paid_confirmed", "refunded"),
        ("draft", "canceled"),
    ],
)
def test_dinheiro_exige_humano(status: OrderStatus, target: OrderStatus) -> None:
    assert can_transition(ctx(status, actor="agent"), target).code == "requires_human"


def test_despacho_exige_pagamento() -> None:
    assert can_transition(ctx("paid_confirmed", payment="pending"), "dispatched").code == "payment_not_confirmed"
    assert can_transition(ctx("paid_confirmed", payment="confirmed"), "dispatched").ok


def test_estado_terminal() -> None:
    assert can_transition(ctx("canceled"), "quoted").code == "terminal_state"
    assert can_transition(ctx("refunded"), "dispatched").code == "terminal_state"


def test_mesmo_estado() -> None:
    assert can_transition(ctx("draft"), "draft").code == "same_status"


def test_assert_transition_levanta_erro() -> None:
    with pytest.raises(OrderTransitionError) as exc:
        assert_transition(ctx("draft", actor="agent"), "canceled")
    assert exc.value.code == "requires_human"


def test_proximos_estados() -> None:
    assert next_statuses("ready") == ("out_for_delivery", "picked_up", "canceled", "refunded")
    assert next_statuses("delivered") == ("refunded",)
    assert next_statuses("canceled") == ()
