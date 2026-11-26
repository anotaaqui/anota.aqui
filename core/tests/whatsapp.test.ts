import { describe, expect, test } from "bun:test";
import { makeTestDb } from "../src/db";
import { enqueue, ensureCustomer } from "../src/outbox/repo";
import { finishCompose, markSentByHuman, startCompose } from "../src/whatsapp/service";

function setup() {
  const db = makeTestDb();
  const customer = ensureCustomer(db, { name: "Joao Silva", phoneE164: "+55 11 99999-0000" });
  const item = enqueue(db, {
    theme: "producao",
    customerId: customer.id,
    body: "Pagamento confirmado! Seu pedido entrou na cozinha.",
  });
  return { db, customer, item };
}

describe("serviço de composição", () => {
  test("inicia composição e trava o item", () => {
    const { db, item } = setup();
    const started = startCompose(db, item.id);

    expect(started.item.status).toBe("inserting");
    expect(started.body).toContain("entrou na cozinha");
    expect(started.phone).toBe("5511999990000");

    expect(() => startCompose(db, item.id)).toThrow();
    db.close();
  });

  test("conclui com sucesso e envia", () => {
    const { db, item } = setup();
    startCompose(db, item.id);
    const inserted = finishCompose(db, item.id, true);

    expect(inserted.status).toBe("inserted");
    expect(inserted.inserted_at).not.toBeNull();

    const sent = markSentByHuman(db, item.id, "manual");
    expect(sent.status).toBe("sent");
    expect(sent.sent_evidence).toBe("manual");
    db.close();
  });

  test("bloqueio registra motivo e mantém na fila", () => {
    const { db, item } = setup();
    startCompose(db, item.id);
    const blocked = finishCompose(db, item.id, false, "composer_not_empty");

    expect(blocked.status).toBe("blocked");
    expect(blocked.blocked_reason).toBe("composer_not_empty");
    db.close();
  });

  test("tema em modo somente clipboard não compõe", () => {
    const { db, item } = setup();
    db.query("UPDATE themes SET insert_allowed = 0 WHERE slug = 'producao'").run();

    expect(() => startCompose(db, item.id)).toThrow();
    db.close();
  });

  test("não envia sem inserir", () => {
    const { db, item } = setup();
    expect(() => markSentByHuman(db, item.id, "manual")).toThrow();
    db.close();
  });
});
