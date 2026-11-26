/** Máquina de estados do pedido. Pura: não toca no banco. */

export const ORDER_STATUSES = [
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
] as const;

export type OrderStatus = (typeof ORDER_STATUSES)[number];
export type Actor = "human" | "agent" | "system";
export type PaymentStatus = "pending" | "confirmed" | "refunded";

export interface OrderContext {
  status: OrderStatus;
  paymentStatus: PaymentStatus;
  actor: Actor;
}

export type TransitionCode =
  | "ok"
  | "invalid_transition"
  | "requires_human"
  | "payment_not_confirmed"
  | "terminal_state"
  | "same_status";

export interface TransitionResult {
  ok: boolean;
  code: TransitionCode;
}

const TRANSITIONS: Record<OrderStatus, readonly OrderStatus[]> = {
  draft: ["quoted", "canceled"],
  quoted: ["awaiting_payment", "canceled"],
  awaiting_payment: ["paid_confirmed", "canceled"],
  paid_confirmed: ["dispatched", "canceled", "refunded"],
  dispatched: ["in_production", "canceled", "refunded"],
  in_production: ["ready", "canceled", "refunded"],
  ready: ["out_for_delivery", "picked_up", "canceled", "refunded"],
  out_for_delivery: ["delivered", "canceled", "refunded"],
  delivered: ["refunded"],
  picked_up: ["refunded"],
  canceled: [],
  refunded: [],
};

export const TERMINAL_STATUSES: ReadonlySet<OrderStatus> = new Set(["canceled", "refunded"]);

/** Dinheiro só se move com humano no circuito. */
const HUMAN_ONLY: ReadonlySet<OrderStatus> = new Set(["paid_confirmed", "canceled", "refunded"]);

export function nextStatuses(status: OrderStatus): readonly OrderStatus[] {
  return TRANSITIONS[status];
}

export function canTransition(ctx: OrderContext, to: OrderStatus): TransitionResult {
  if (ctx.status === to) return { ok: false, code: "same_status" };
  if (TERMINAL_STATUSES.has(ctx.status)) return { ok: false, code: "terminal_state" };
  if (!TRANSITIONS[ctx.status].includes(to)) return { ok: false, code: "invalid_transition" };
  if (HUMAN_ONLY.has(to) && ctx.actor !== "human") return { ok: false, code: "requires_human" };
  if (to === "dispatched" && ctx.paymentStatus !== "confirmed") {
    return { ok: false, code: "payment_not_confirmed" };
  }
  return { ok: true, code: "ok" };
}

export class OrderTransitionError extends Error {
  constructor(
    public readonly code: TransitionCode,
    public readonly from: OrderStatus,
    public readonly to: OrderStatus,
  ) {
    super(`transição ${from} -> ${to} recusada: ${code}`);
    this.name = "OrderTransitionError";
  }
}

export function assertTransition(ctx: OrderContext, to: OrderStatus): void {
  const result = canTransition(ctx, to);
  if (!result.ok) throw new OrderTransitionError(result.code, ctx.status, to);
}
