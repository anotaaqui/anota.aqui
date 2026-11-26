"""Máquina de estados do pedido. Pura: não toca no banco."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

OrderStatus = Literal[
    "draft",
    "quoted",
    "awaiting_payment",
    "paid_confirmed",
    "dispatched",
    "in_production",
    "ready",
    "out_for_delivery",
    "delivered",
    "picked_up",
    "canceled",
    "refunded",
]

Actor = Literal["human", "agent", "system", "provider"]
PaymentStatus = Literal["pending", "confirmed", "refunded"]
PaymentSource = Literal["mercadopago_poll", "admin_declaration", "manual"]

TransitionCode = Literal[
    "ok",
    "invalid_transition",
    "requires_human",
    "payment_not_confirmed",
    "terminal_state",
    "same_status",
    "unverified_payment",
    "amount_mismatch",
]

ORDER_STATUSES: tuple[OrderStatus, ...] = (
    "draft",
    "quoted",
    "awaiting_payment",
    "paid_confirmed",
    "dispatched",
    "in_production",
    "ready",
    "out_for_delivery",
    "delivered",
    "picked_up",
    "canceled",
    "refunded",
)

TRANSITIONS: dict[OrderStatus, tuple[OrderStatus, ...]] = {
    "draft": ("quoted", "canceled"),
    "quoted": ("awaiting_payment", "canceled"),
    "awaiting_payment": ("paid_confirmed", "canceled"),
    "paid_confirmed": ("dispatched", "canceled", "refunded"),
    "dispatched": ("in_production", "canceled", "refunded"),
    "in_production": ("ready", "canceled", "refunded"),
    "ready": ("out_for_delivery", "picked_up", "canceled", "refunded"),
    "out_for_delivery": ("delivered", "canceled", "refunded"),
    "delivered": ("refunded",),
    "picked_up": ("refunded",),
    "canceled": (),
    "refunded": (),
}

TERMINAL_STATUSES: frozenset[OrderStatus] = frozenset({"canceled", "refunded"})

# Só humano cancela ou estorna. `paid_confirmed` tem regra própria abaixo.
HUMAN_ONLY: frozenset[OrderStatus] = frozenset({"canceled", "refunded"})


@dataclass(frozen=True, slots=True)
class PaymentEvidence:
    source: PaymentSource
    verified: bool
    amount_cents: int


@dataclass(frozen=True, slots=True)
class OrderContext:
    status: OrderStatus
    payment_status: PaymentStatus
    actor: Actor
    evidence: PaymentEvidence | None = None
    expected_total_cents: int | None = None


@dataclass(frozen=True, slots=True)
class TransitionResult:
    ok: bool
    code: TransitionCode


class OrderTransitionError(RuntimeError):
    def __init__(self, code: TransitionCode, source: OrderStatus, target: OrderStatus) -> None:
        super().__init__(f"transicao {source} -> {target} recusada: {code}")
        self.code = code
        self.source = source
        self.target = target


def next_statuses(status: OrderStatus) -> tuple[OrderStatus, ...]:
    return TRANSITIONS[status]


def can_transition(context: OrderContext, target: OrderStatus) -> TransitionResult:
    if context.status == target:
        return TransitionResult(False, "same_status")
    if context.status in TERMINAL_STATUSES:
        return TransitionResult(False, "terminal_state")
    if target not in TRANSITIONS[context.status]:
        return TransitionResult(False, "invalid_transition")

    if target in HUMAN_ONLY and context.actor != "human":
        return TransitionResult(False, "requires_human")

    if target == "paid_confirmed":
        if context.actor == "provider":
            evidence = context.evidence
            if evidence is None or not evidence.verified:
                return TransitionResult(False, "unverified_payment")
            if (
                context.expected_total_cents is not None
                and evidence.amount_cents != context.expected_total_cents
            ):
                return TransitionResult(False, "amount_mismatch")
        elif context.actor != "human":
            return TransitionResult(False, "requires_human")

    if target == "dispatched" and context.payment_status != "confirmed":
        return TransitionResult(False, "payment_not_confirmed")

    return TransitionResult(True, "ok")


def assert_transition(context: OrderContext, target: OrderStatus) -> None:
    result = can_transition(context, target)
    if not result.ok:
        raise OrderTransitionError(result.code, context.status, target)
