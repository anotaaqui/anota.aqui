import type { Database } from "bun:sqlite";
import { uuidv7 } from "../ids";
import type { Actor } from "../orders/fsm";

export const OUTBOX_STATUSES = [
  "queued",
  "inserting",
  "inserted",
  "sent",
  "blocked",
  "canceled",
  "expired",
] as const;

export type OutboxStatus = (typeof OUTBOX_STATUSES)[number];
export type SentEvidence = "manual" | "observed";

export interface OutboxItemRow {
  id: string;
  theme: string;
  theme_id: string;
  customer_id: string;
  thread_id: string | null;
  order_id: string | null;
  template_id: string | null;
  body: string;
  status: OutboxStatus;
  priority: number;
  attempts: number;
  inserted_at: number | null;
  sent_at: number | null;
  sent_evidence: SentEvidence | null;
  blocked_reason: string | null;
  expires_at: number | null;
  run_id: string | null;
  created_at: number;
  updated_at: number;
}

export class OutboxError extends Error {
  constructor(
    public readonly code: string,
    message?: string,
  ) {
    super(message ?? code);
    this.name = "OutboxError";
  }
}

const SELECT_ITEM = `
  SELECT i.*, t.slug AS theme
  FROM outbox_items i
  JOIN themes t ON t.id = i.theme_id
`;

export function getItem(db: Database, id: string): OutboxItemRow | null {
  return db.query(`${SELECT_ITEM} WHERE i.id = ?`).get(id) as OutboxItemRow | null;
}

export interface EnsureCustomerInput {
  name?: string;
  phoneE164: string;
}

/** Upsert por telefone; devolve o cliente. */
export function ensureCustomer(db: Database, input: EnsureCustomerInput): { id: string; phone_e164: string } {
  const digits = String(input.phoneE164).replace(/\D+/g, "");
  if (digits.length < 10) throw new OutboxError("invalid_phone", "telefone inválido");

  const now = Date.now();
  const row = db
    .query(
      `INSERT INTO customers (id, name, phone_e164, created_at, updated_at)
       VALUES (?, ?, ?, ?, ?)
       ON CONFLICT(phone_e164) DO UPDATE SET
         name = COALESCE(excluded.name, customers.name),
         updated_at = excluded.updated_at
       RETURNING id, phone_e164`,
    )
    .get(uuidv7(now), input.name ?? null, digits, now, now) as { id: string; phone_e164: string } | null;

  if (!row) throw new OutboxError("customer_failed");
  return row;
}

export interface EnqueueInput {
  theme: string;
  customerId: string;
  body: string;
  orderId?: string;
  templateId?: string;
  priority?: number;
  runId?: string;
  actor?: Actor;
}

export function enqueue(db: Database, input: EnqueueInput): OutboxItemRow {
  const body = String(input.body ?? "").trim();
  if (body.length === 0) throw new OutboxError("empty_body");
  if (body.length > 4000) throw new OutboxError("body_too_long");

  const theme = db
    .query("SELECT id FROM themes WHERE slug = ? AND active = 1")
    .get(input.theme) as { id: string } | null;
  if (!theme) throw new OutboxError("unknown_theme", `tema desconhecido: ${input.theme}`);

  const customer = db.query("SELECT id FROM customers WHERE id = ?").get(input.customerId) as
    | { id: string }
    | null;
  if (!customer) throw new OutboxError("unknown_customer");

  const actor: Actor = input.actor ?? "agent";
  const now = Date.now();
  const id = uuidv7(now);

  const run = db.transaction(() => {
    db.query(
      `INSERT INTO outbox_items (
         id, theme_id, customer_id, order_id, template_id, body, status, priority, run_id, created_at, updated_at
       ) VALUES (?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?)`,
    ).run(
      id,
      theme.id,
      customer.id,
      input.orderId ?? null,
      input.templateId ?? null,
      body,
      input.priority ?? 50,
      input.runId ?? null,
      now,
      now,
    );

    db.query(
      `INSERT INTO outbox_events (id, item_id, from_status, to_status, actor, run_id, ts)
       VALUES (?, ?, NULL, 'queued', ?, ?, ?)`,
    ).run(uuidv7(now), id, actor, input.runId ?? null, now);
  });

  run();

  const item = getItem(db, id);
  if (!item) throw new OutboxError("enqueue_failed");
  return item;
}

export function listUnanswered(db: Database, themeSlug?: string): OutboxItemRow[] {
  return db
    .query(
      `${SELECT_ITEM}
       WHERE i.status IN ('queued', 'blocked')
         AND (? IS NULL OR t.slug = ?)
       ORDER BY i.priority ASC, i.created_at ASC`,
    )
    .all(themeSlug ?? null, themeSlug ?? null) as OutboxItemRow[];
}

export function listByStatus(db: Database, status: OutboxStatus, themeSlug?: string): OutboxItemRow[] {
  return db
    .query(
      `${SELECT_ITEM}
       WHERE i.status = ?
         AND (? IS NULL OR t.slug = ?)
       ORDER BY i.priority ASC, i.created_at ASC`,
    )
    .all(status, themeSlug ?? null, themeSlug ?? null) as OutboxItemRow[];
}

interface Patch {
  inserted_at?: number;
  sent_at?: number;
  sent_evidence?: SentEvidence;
  blocked_reason?: string | null;
  expires_at?: number | null;
  attempts?: number;
}

interface UpdateOptions {
  actor: Actor;
  actorRef?: string;
  runId?: string;
  meta?: Record<string, unknown>;
}

const ALLOWED: Record<OutboxStatus, readonly OutboxStatus[]> = {
  queued: ["inserting", "inserted", "blocked", "canceled", "expired"],
  inserting: ["inserted", "blocked", "queued", "canceled"],
  inserted: ["sent", "queued", "canceled", "expired"],
  sent: [],
  blocked: ["queued", "inserting", "inserted", "canceled", "expired"],
  canceled: [],
  expired: [],
};

function update(
  db: Database,
  itemId: string,
  to: OutboxStatus,
  patch: Patch,
  options: UpdateOptions,
): OutboxItemRow {
  const run = db.transaction(() => {
    const item = getItem(db, itemId);
    if (!item) throw new OutboxError("item_not_found");
    if (!ALLOWED[item.status].includes(to)) {
      throw new OutboxError("invalid_transition", `${item.status} -> ${to}`);
    }

    const now = Date.now();
    const sets = ["status = ?", "updated_at = ?"];
    const params: (string | number | null)[] = [to, now];

    if (patch.inserted_at !== undefined) {
      sets.push("inserted_at = ?");
      params.push(patch.inserted_at);
    }
    if (patch.sent_at !== undefined) {
      sets.push("sent_at = ?");
      params.push(patch.sent_at);
    }
    if (patch.sent_evidence !== undefined) {
      sets.push("sent_evidence = ?");
      params.push(patch.sent_evidence);
    }
    if (patch.blocked_reason !== undefined) {
      sets.push("blocked_reason = ?");
      params.push(patch.blocked_reason);
    }
    if (patch.expires_at !== undefined) {
      sets.push("expires_at = ?");
      params.push(patch.expires_at);
    }
    if (patch.attempts !== undefined) {
      sets.push("attempts = ?");
      params.push(patch.attempts);
    }

    params.push(itemId, item.status);
    const result = db
      .query(`UPDATE outbox_items SET ${sets.join(", ")} WHERE id = ? AND status = ?`)
      .run(...params);

    if (result.changes !== 1) throw new OutboxError("conflict");

    db.query(
      `INSERT INTO outbox_events (id, item_id, from_status, to_status, actor, actor_ref, run_id, ts, meta_json)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
    ).run(
      uuidv7(now),
      itemId,
      item.status,
      to,
      options.actor,
      options.actorRef ?? null,
      options.runId ?? null,
      now,
      options.meta ? JSON.stringify(options.meta) : null,
    );
  });

  run();

  const updated = getItem(db, itemId);
  if (!updated) throw new OutboxError("item_not_found");
  return updated;
}

export function markInserting(db: Database, itemId: string, options: UpdateOptions): OutboxItemRow {
  return update(db, itemId, "inserting", { attempts: 1 }, options);
}

export function markInserted(db: Database, itemId: string, options: UpdateOptions): OutboxItemRow {
  return update(db, itemId, "inserted", { inserted_at: Date.now() }, options);
}

export function markBlocked(
  db: Database,
  itemId: string,
  reason: string,
  options: UpdateOptions,
): OutboxItemRow {
  return update(db, itemId, "blocked", { blocked_reason: reason }, { ...options, meta: { reason } });
}

export function markSent(
  db: Database,
  itemId: string,
  evidence: SentEvidence,
  options: UpdateOptions,
): OutboxItemRow {
  return update(db, itemId, "sent", { sent_at: Date.now(), sent_evidence: evidence }, options);
}

export function requeue(db: Database, itemId: string, options: UpdateOptions): OutboxItemRow {
  return update(db, itemId, "queued", { blocked_reason: null }, options);
}

/** Edita o corpo de um item ainda não despachado, registrando o evento. */
export function editBody(
  db: Database,
  itemId: string,
  body: string,
  options: UpdateOptions,
): OutboxItemRow {
  const text = String(body ?? "").trim();
  if (text.length === 0 || text.length > 4000) throw new OutboxError("invalid_body");

  const run = db.transaction(() => {
    const item = getItem(db, itemId);
    if (!item) throw new OutboxError("item_not_found");
    if (item.status !== "queued" && item.status !== "blocked") {
      throw new OutboxError("invalid_state", `não é possível editar em ${item.status}`);
    }

    const now = Date.now();
    const result = db
      .query("UPDATE outbox_items SET body = ?, updated_at = ? WHERE id = ? AND status = ?")
      .run(text, now, itemId, item.status);
    if (result.changes !== 1) throw new OutboxError("conflict");

    db.query(
      `INSERT INTO outbox_events (id, item_id, from_status, to_status, actor, actor_ref, run_id, ts, meta_json)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
    ).run(
      uuidv7(now),
      itemId,
      item.status,
      item.status,
      options.actor,
      options.actorRef ?? null,
      options.runId ?? null,
      now,
      JSON.stringify({ edited: true }),
    );
  });

  run();

  const updated = getItem(db, itemId);
  if (!updated) throw new OutboxError("item_not_found");
  return updated;
}

export function cancelItem(
  db: Database,
  itemId: string,
  reason: string,
  options: UpdateOptions,
): OutboxItemRow {
  return update(db, itemId, "canceled", {}, { ...options, meta: { reason } });
}
