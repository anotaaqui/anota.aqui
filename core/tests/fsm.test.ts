import { describe, expect, test } from "bun:test";
import { canTransition, nextStatuses, type Actor, type OrderStatus } from "../src/orders/fsm";

const human: Actor = "human";
const agent: Actor = "agent";

function ctx(status: OrderStatus, actor: Actor = human, paymentStatus: "pending" | "confirmed" | "refunded" = "confirmed") {
  return { status, paymentStatus, actor };
}

describe("fsm do pedido", () => {
  test("caminho feliz completo", () => {
    const path: OrderStatus[] = [
      "draft",
      "quoted",
      "awaiting_payment",
      "paid_confirmed",
      "dispatched",
      "in_production",
      "ready",
      "out_for_delivery",
      "delivered",
    ];

    for (let i = 0; i < path.length - 1; i += 1) {
      const result = canTransition(ctx(path[i]!), path[i + 1]!);
      expect(result.code).toBe("ok");
    }
  });

  test("retirada no balcao termina em picked_up", () => {
    expect(canTransition(ctx("ready"), "picked_up").ok).toBe(true);
  });

  test("pulos de etapa são recusados", () => {
    expect(canTransition(ctx("draft"), "paid_confirmed").code).toBe("invalid_transition");
    expect(canTransition(ctx("quoted"), "dispatched").code).toBe("invalid_transition");
  });

  test("dinheiro exige humano", () => {
    expect(canTransition(ctx("awaiting_payment", agent), "paid_confirmed").code).toBe("requires_human");
    expect(canTransition(ctx("paid_confirmed", agent), "refunded").code).toBe("requires_human");
    expect(canTransition(ctx("draft", agent), "canceled").code).toBe("requires_human");
  });

  test("despacho exige pagamento confirmado", () => {
    expect(canTransition(ctx("paid_confirmed", human, "pending"), "dispatched").code).toBe(
      "payment_not_confirmed",
    );
    expect(canTransition(ctx("paid_confirmed", human, "confirmed"), "dispatched").ok).toBe(true);
  });

  test("estado terminal não sai", () => {
    expect(canTransition(ctx("canceled"), "quoted").code).toBe("terminal_state");
    expect(canTransition(ctx("refunded"), "dispatched").code).toBe("terminal_state");
  });

  test("mesmo estado é recusado", () => {
    expect(canTransition(ctx("draft"), "draft").code).toBe("same_status");
  });

  test("mapa de próximos estados", () => {
    expect(nextStatuses("ready")).toEqual(["out_for_delivery", "picked_up", "canceled", "refunded"]);
    expect(nextStatuses("delivered")).toEqual(["refunded"]);
    expect(nextStatuses("canceled")).toEqual([]);
  });
});
