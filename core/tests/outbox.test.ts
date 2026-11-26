import { describe, expect, test } from "bun:test";
import { makeTestDb } from "../src/db";
import {
  OutboxError,
  cancelItem,
  enqueue,
  ensureCustomer,
  getItem,
  listByStatus,
  listUnanswered,
  markBlocked,
  markInserted,
  markInserting,
  markSent,
  requeue,
} from "../src/outbox/repo";

function setup() {
  const db = makeTestDb();
  const customer = ensureCustomer(db, { name: "Joao Silva", phoneE164: "+55 11 99999-0000" });
  return { db, customer };
}

describe("caixa de saída", () => {
  test("enfileira e aparece como não respondida", () => {
    const { db, customer } = setup();
    const item = enqueue(db, {
      theme: "producao",
      customerId: customer.id,
      body: "Pagamento confirmado! Seu pedido entrou na cozinha.",
      runId: "run_1",
    });

    expect(item.status).toBe("queued");
    expect(item.theme).toBe("producao");

    const unanswered = listUnanswered(db);
    expect(unanswered).toHaveLength(1);
    expect(unanswered[0]!.id).toBe(item.id);
    db.close();
  });

  test("ciclo completo queued → inserted → sent", () => {
    const { db, customer } = setup();
    const item = enqueue(db, { theme: "entrega", customerId: customer.id, body: "Seu pedido saiu." });

    markInserting(db, item.id, { actor: "human" });
    const inserted = markInserted(db, item.id, { actor: "human" });
    expect(inserted.status).toBe("inserted");
    expect(inserted.inserted_at).not.toBeNull();
    expect(listUnanswered(db)).toHaveLength(0);

    const sent = markSent(db, item.id, "manual", { actor: "human" });
    expect(sent.status).toBe("sent");
    expect(sent.sent_at).not.toBeNull();
    expect(sent.sent_evidence).toBe("manual");
    expect(listByStatus(db, "sent")).toHaveLength(1);

    const events = db
      .query("SELECT to_status FROM outbox_events WHERE item_id = ? ORDER BY ts")
      .all(item.id) as { to_status: string }[];
    expect(events.map((e) => e.to_status)).toEqual(["queued", "inserting", "inserted", "sent"]);
    db.close();
  });

  test("não marca como enviada sem inserir", () => {
    const { db, customer } = setup();
    const item = enqueue(db, { theme: "pedido", customerId: customer.id, body: "Oi" });

    let code = "";
    try {
      markSent(db, item.id, "manual", { actor: "human" });
    } catch (error) {
      expect(error).toBeInstanceOf(OutboxError);
      code = (error as OutboxError).code;
    }
    expect(code).toBe("invalid_transition");
    expect(getItem(db, item.id)?.status).toBe("queued");
    db.close();
  });

  test("bloqueio guarda motivo e continua na caixa", () => {
    const { db, customer } = setup();
    const item = enqueue(db, { theme: "pagamento", customerId: customer.id, body: "Pode enviar o comprovante?" });

    const blocked = markBlocked(db, item.id, "composer_not_empty", { actor: "human" });
    expect(blocked.status).toBe("blocked");
    expect(blocked.blocked_reason).toBe("composer_not_empty");
    expect(listUnanswered(db)).toHaveLength(1);
    db.close();
  });

  test("requeue limpa bloqueio", () => {
    const { db, customer } = setup();
    const item = enqueue(db, { theme: "suporte", customerId: customer.id, body: "Oi" });
    markBlocked(db, item.id, "wrong_chat", { actor: "human" });

    const back = requeue(db, item.id, { actor: "human" });
    expect(back.status).toBe("queued");
    expect(back.blocked_reason).toBeNull();
    db.close();
  });

  test("cancelamento sai da caixa", () => {
    const { db, customer } = setup();
    const item = enqueue(db, { theme: "posvenda", customerId: customer.id, body: "Como foi?" });
    const canceled = cancelItem(db, item.id, "cliente pediu para nao enviar", { actor: "human" });

    expect(canceled.status).toBe("canceled");
    expect(listUnanswered(db)).toHaveLength(0);
    db.close();
  });

  test("tema desconhecido é recusado", () => {
    const { db, customer } = setup();
    expect(() =>
      enqueue(db, { theme: "inexistente", customerId: customer.id, body: "oi" }),
    ).toThrow();
    db.close();
  });

  test("corpo vazio é recusado", () => {
    const { db, customer } = setup();
    expect(() => enqueue(db, { theme: "pedido", customerId: customer.id, body: "   " })).toThrow();
    db.close();
  });

  test("fila por tema", () => {
    const { db, customer } = setup();
    enqueue(db, { theme: "pedido", customerId: customer.id, body: "a" });
    enqueue(db, { theme: "pedido", customerId: customer.id, body: "b" });
    enqueue(db, { theme: "producao", customerId: customer.id, body: "c" });

    expect(listUnanswered(db, "pedido")).toHaveLength(2);
    expect(listUnanswered(db, "producao")).toHaveLength(1);
    expect(listUnanswered(db, "entrega")).toHaveLength(0);
    db.close();
  });
});
