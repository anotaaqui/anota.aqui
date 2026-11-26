import type { Database } from "bun:sqlite";
import { uuidv7 } from "../ids";
import { assertCents } from "../money";
import { assertTransition, type Actor, type OrderStatus, type PaymentStatus } from "./fsm";

export type Channel = "whatsapp" | "panel" | "qr" | "phone";

export interface CreateOrderItemInput {
  itemId?: string;
  name: string;
  unitPriceCents: number;
  qty: number;
  stationId?: string;
  notes?: string;
}

export interface CreateOrderInput {
  customerId: string;
  channel: Channel;
  items: CreateOrderItemInput[];
  deliveryFeeCents?: number;
  discountCents?: number;
  zoneId?: string;
  addressId?: string;
  notes?: string;
  createdBy?: string;
  runId?: string;
}

export interface OrderRow {
  id: string;
  number: number;
  customer_id: string;
  channel: Channel;
  status: OrderStatus;
  subtotal_cents: number;
  delivery_fee_cents: number;
  discount_cents: number;
  total_cents: number;
  payment_method: string | null;
  payment_status: PaymentStatus;
  created_at: number;
  updated_at: number;
}

function event(
  db: Database,
  orderId: string,
  from: OrderStatus | null,
  to: OrderStatus,
  actor: Actor,
  actorRef?: string,
  runId?: string,
): void {
  db.query(
    `INSERT INTO order_events (id, order_id, from_status, to_status, actor, actor_ref, run_id, ts)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
  ).run(uuidv7(), orderId, from, to, actor, actorRef ?? null, runId ?? null, Date.now());
}

export function getOrder(db: Database, id: string): OrderRow | null {
  return db.query("SELECT * FROM orders WHERE id = ?").get(id) as OrderRow | null;
}

export function createOrder(db: Database, input: CreateOrderInput): OrderRow {
  if (!input.items.length) throw new Error("pedido sem itens");

  const subtotal = input.items.reduce((total, item) => {
    if (!Number.isInteger(item.qty) || item.qty <= 0) throw new Error(`quantidade inválida: ${item.qty}`);
    return total + assertCents(item.unitPriceCents, "preço unitário") * item.qty;
  }, 0);

  const fee = assertCents(input.deliveryFeeCents ?? 0, "taxa de entrega");
  const discount = assertCents(input.discountCents ?? 0, "desconto");
  const total = subtotal + fee - discount;
  if (total < 0) throw new Error("total negativo");

  const now = Date.now();
  const id = uuidv7(now);

  const run = db.transaction(() => {
    const next = db.query("SELECT COALESCE(MAX(number), 0) + 1 AS next FROM orders").get() as { next: number };
    const number = next.next;

    db.query(
      `INSERT INTO orders (
         id, number, customer_id, channel, status,
         subtotal_cents, delivery_fee_cents, discount_cents, total_cents,
         payment_status, address_id, zone_id, notes, created_by, created_at, updated_at
       ) VALUES (?, ?, ?, ?, 'draft', ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?)`,
    ).run(
      id,
      number,
      input.customerId,
      input.channel,
      subtotal,
      fee,
      discount,
      total,
      input.addressId ?? null,
      input.zoneId ?? null,
      input.notes ?? null,
      input.createdBy ?? null,
      now,
      now,
    );

    for (const item of input.items) {
      db.query(
        `INSERT INTO order_items (
           id, order_id, item_id, name_snapshot, unit_price_cents, qty, notes, station_id, created_at
         ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      ).run(
        uuidv7(now),
        id,
        item.itemId ?? null,
        item.name,
        item.unitPriceCents,
        item.qty,
        item.notes ?? null,
        item.stationId ?? null,
        now,
      );
    }

    event(db, id, null, "draft", "human", input.createdBy, input.runId);
  });

  run();

  const created = getOrder(db, id);
  if (!created) throw new Error("pedido não encontrado após criação");
  return created;
}

export interface TransitionOptions {
  actor: Actor;
  actorRef?: string;
  runId?: string;
}

export function transitionOrder(
  db: Database,
  orderId: string,
  to: OrderStatus,
  options: TransitionOptions,
): OrderRow {
  const run = db.transaction(() => {
    const order = getOrder(db, orderId);
    if (!order) throw new Error(`pedido não encontrado: ${orderId}`);

    assertTransition(
      { status: order.status, paymentStatus: order.payment_status, actor: options.actor },
      to,
    );

    const now = Date.now();
    const result = db
      .query("UPDATE orders SET status = ?, updated_at = ? WHERE id = ? AND status = ?")
      .run(to, now, orderId, order.status);

    if (result.changes !== 1) throw new Error("conflito de concorrência na transição");

    event(db, orderId, order.status, to, options.actor, options.actorRef, options.runId);
  });

  run();

  const updated = getOrder(db, orderId);
  if (!updated) throw new Error("pedido não encontrado após transição");
  return updated;
}

export interface ConfirmPaymentInput {
  orderId: string;
  amountCents: number;
  method: "pix_static" | "cash" | "card" | "stripe";
  confirmedBy: string;
  evidenceRef?: string;
  runId?: string;
}

/**
 * Confirmação manual de pagamento (gate humano) e transição atômica para
 * paid_confirmed. O sistema nunca confia na mensagem do cliente.
 */
export function confirmPayment(db: Database, input: ConfirmPaymentInput): OrderRow {
  assertCents(input.amountCents, "valor do pagamento");

  const run = db.transaction(() => {
    const order = getOrder(db, input.orderId);
    if (!order) throw new Error(`pedido não encontrado: ${input.orderId}`);

    assertTransition(
      { status: order.status, paymentStatus: order.payment_status, actor: "human" },
      "paid_confirmed",
    );

    if (input.amountCents > order.total_cents) {
      throw new Error(`pagamento maior que o total (${input.amountCents} > ${order.total_cents})`);
    }

    const now = Date.now();
    db.query(
      `INSERT INTO payments (
         id, order_id, method, amount_cents, status, confirmed_by, evidence_ref, created_at, confirmed_at
       ) VALUES (?, ?, ?, ?, 'confirmed', ?, ?, ?, ?)`,
    ).run(
      uuidv7(now),
      order.id,
      input.method,
      input.amountCents,
      input.confirmedBy,
      input.evidenceRef ?? null,
      now,
      now,
    );

    db.query(
      "UPDATE orders SET status = 'paid_confirmed', payment_status = 'confirmed', payment_method = ?, updated_at = ? WHERE id = ?",
    ).run(input.method, now, order.id);

    event(db, order.id, order.status, "paid_confirmed", "human", input.confirmedBy, input.runId);
  });

  run();

  const updated = getOrder(db, input.orderId);
  if (!updated) throw new Error("pedido não encontrado após pagamento");
  return updated;
}
