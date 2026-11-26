import { describe, expect, test } from "bun:test";
import { makeTestDb } from "../src/db";
import { OrderTransitionError } from "../src/orders/fsm";
import { confirmPayment, createOrder, getOrder, transitionOrder } from "../src/orders/repo";
import { ensureCustomer } from "../src/outbox/repo";

function setup() {
  const db = makeTestDb();
  const customer = ensureCustomer(db, { name: "Joao Silva", phoneE164: "+55 11 99999-0000" });
  const order = createOrder(db, {
    customerId: customer.id,
    channel: "whatsapp",
    items: [
      { name: "X-Burguer", unitPriceCents: 1890, qty: 2 },
      { name: "Batata grande", unitPriceCents: 1200, qty: 1 },
    ],
    deliveryFeeCents: 500,
    createdBy: "atendente",
  });
  return { db, customer, order };
}

describe("repositório de pedidos", () => {
  test("cria pedido com total correto", () => {
    const { db, order } = setup();
    expect(order.subtotal_cents).toBe(4980);
    expect(order.delivery_fee_cents).toBe(500);
    expect(order.total_cents).toBe(5480);
    expect(order.status).toBe("draft");
    expect(order.payment_status).toBe("pending");
    db.close();
  });

  test("numeração sequencial", () => {
    const { db, customer, order } = setup();
    const second = createOrder(db, {
      customerId: customer.id,
      channel: "panel",
      items: [{ name: "Agua", unitPriceCents: 300, qty: 1 }],
    });
    expect(order.number).toBe(1);
    expect(second.number).toBe(2);
    db.close();
  });

  test("agente não confirma pagamento", () => {
    const { db, order } = setup();
    transitionOrder(db, order.id, "quoted", { actor: "human" });
    transitionOrder(db, order.id, "awaiting_payment", { actor: "human" });

    let code = "";
    try {
      transitionOrder(db, order.id, "paid_confirmed", { actor: "agent" });
    } catch (error) {
      expect(error).toBeInstanceOf(OrderTransitionError);
      code = (error as OrderTransitionError).code;
    }
    expect(code).toBe("requires_human");
    db.close();
  });

  test("confirmação manual leva a paid_confirmed e despacha", () => {
    const { db, order } = setup();
    transitionOrder(db, order.id, "quoted", { actor: "human" });
    transitionOrder(db, order.id, "awaiting_payment", { actor: "human" });

    const paid = confirmPayment(db, {
      orderId: order.id,
      amountCents: order.total_cents,
      method: "pix_static",
      confirmedBy: "atendente",
      evidenceRef: "comprovante-1",
    });

    expect(paid.status).toBe("paid_confirmed");
    expect(paid.payment_status).toBe("confirmed");
    expect(paid.payment_method).toBe("pix_static");

    const dispatched = transitionOrder(db, order.id, "dispatched", { actor: "human" });
    expect(dispatched.status).toBe("dispatched");
    db.close();
  });

  test("não despacha com pagamento pendente", () => {
    const { db, order } = setup();
    db.query("UPDATE orders SET status = 'paid_confirmed' WHERE id = ?").run(order.id);

    let code = "";
    try {
      transitionOrder(db, order.id, "dispatched", { actor: "human" });
    } catch (error) {
      code = (error as OrderTransitionError).code;
    }
    expect(code).toBe("payment_not_confirmed");
    db.close();
  });

  test("pagamento maior que o total é recusado", () => {
    const { db, order } = setup();
    transitionOrder(db, order.id, "quoted", { actor: "human" });
    transitionOrder(db, order.id, "awaiting_payment", { actor: "human" });

    expect(() =>
      confirmPayment(db, {
        orderId: order.id,
        amountCents: order.total_cents + 1,
        method: "cash",
        confirmedBy: "atendente",
      }),
    ).toThrow();
    db.close();
  });

  test("eventos registram cada transição", () => {
    const { db, order } = setup();
    transitionOrder(db, order.id, "quoted", { actor: "human" });
    transitionOrder(db, order.id, "awaiting_payment", { actor: "human" });
    confirmPayment(db, {
      orderId: order.id,
      amountCents: order.total_cents,
      method: "pix_static",
      confirmedBy: "atendente",
    });

    const events = db
      .query("SELECT to_status, actor FROM order_events WHERE order_id = ? ORDER BY ts")
      .all(order.id) as { to_status: string; actor: string }[];

    expect(events.map((e) => e.to_status)).toEqual([
      "draft",
      "quoted",
      "awaiting_payment",
      "paid_confirmed",
    ]);
    expect(events.at(-1)?.actor).toBe("human");
    expect(getOrder(db, order.id)?.status).toBe("paid_confirmed");
    db.close();
  });
});
