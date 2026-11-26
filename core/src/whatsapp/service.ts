import type { Database } from "bun:sqlite";
import type { Actor } from "../orders/fsm";
import {
  OutboxError,
  markBlocked,
  markInserted,
  markInserting,
  markSent,
  type OutboxItemRow,
  type SentEvidence,
} from "../outbox/repo";

interface ComposeRow extends OutboxItemRow {
  insert_allowed: number;
  phone_e164: string;
  customer_name: string | null;
}

export interface ComposeStart {
  item: OutboxItemRow;
  phone: string;
  customerName: string;
  body: string;
}

/**
 * Inicia a composição: valida as guardas do core e marca o item como
 * `inserting`. O DOM (campo vazio, cabeçalho) é validado pelo cliente local.
 * Nunca envia.
 */
export function startCompose(db: Database, itemId: string, actor: Actor = "human"): ComposeStart {
  const row = db
    .query(
      `SELECT i.*, t.slug AS theme, t.insert_allowed, c.phone_e164, c.name AS customer_name
       FROM outbox_items i
       JOIN themes t ON t.id = i.theme_id
       JOIN customers c ON c.id = i.customer_id
       WHERE i.id = ?`,
    )
    .get(itemId) as ComposeRow | null;

  if (!row) throw new OutboxError("item_not_found");
  if (row.status !== "queued" && row.status !== "blocked") {
    throw new OutboxError("invalid_state", `status ${row.status}`);
  }
  if (!row.insert_allowed) throw new OutboxError("theme_locked");
  if (String(row.phone_e164).replace(/\D+/g, "").length < 10) {
    throw new OutboxError("chat_not_found");
  }

  const item = markInserting(db, itemId, { actor });
  return {
    item,
    phone: row.phone_e164,
    customerName: row.customer_name ?? "",
    body: row.body,
  };
}

/** Conclui a tentativa de composição: inserted ou blocked com motivo. */
export function finishCompose(
  db: Database,
  itemId: string,
  ok: boolean,
  reason?: string,
  actor: Actor = "human",
): OutboxItemRow {
  if (ok) return markInserted(db, itemId, { actor });
  return markBlocked(db, itemId, reason ?? "insert_failed", { actor });
}

/** Marca como enviada. Só a partir de `inserted`. */
export function markSentByHuman(
  db: Database,
  itemId: string,
  evidence: SentEvidence,
  actor: Actor = "human",
): OutboxItemRow {
  return markSent(db, itemId, evidence, { actor });
}
