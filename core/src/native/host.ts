import type { Database } from "bun:sqlite";
import type { Readable, Writable } from "node:stream";
import { OutboxError, getItem, listByStatus, listUnanswered } from "../outbox/repo";
import { PRODUCT_NAME, PRODUCT_VERSION } from "../version";
import { decodeNative, encodeNative } from "./frames";
import { finishCompose, markSentByHuman, startCompose } from "../whatsapp/service";

interface Incoming {
  id?: string | number;
  type: string;
  [key: string]: unknown;
}

function itemsFor(db: Database, type: "list" | "status", theme?: string, status?: string) {
  if (type === "status" && status) {
    return listByStatus(db, status as never, theme);
  }
  return listUnanswered(db, theme);
}

/** Processa uma mensagem do native host. Exportado para testes. */
export function handleNativeMessage(db: Database, message: Incoming): unknown {
  const base = { request_id: message.id ?? null };

  switch (message.type) {
    case "hello":
      return {
        ...base,
        type: "ready",
        product: PRODUCT_NAME,
        version: PRODUCT_VERSION,
        capabilities: ["outbox.list", "compose.start", "compose.finish", "mark_sent", "themes.list"],
      };

    case "ping":
      return { ...base, type: "pong" };

    case "outbox.list": {
      const theme = typeof message.theme === "string" ? message.theme : undefined;
      const status = typeof message.status === "string" ? message.status : undefined;
      const items = itemsFor(db, status ? "status" : "list", theme, status);
      return {
        ...base,
        type: "outbox.list.result",
        items: items.map((item) => ({
          id: item.id,
          theme: item.theme,
          customer_id: item.customer_id,
          status: item.status,
          priority: item.priority,
          body: item.body,
          blocked_reason: item.blocked_reason,
          created_at: item.created_at,
        })),
      };
    }

    case "themes.list": {
      const rows = db
        .query(
          `SELECT t.slug, t.name, t.sla_minutes, t.insert_allowed,
                  SUM(CASE WHEN i.status IN ('queued','blocked') THEN 1 ELSE 0 END) AS unanswered
           FROM themes t
           LEFT JOIN outbox_items i ON i.theme_id = t.id
           GROUP BY t.id
           ORDER BY t.priority`,
        )
        .all() as {
        slug: string;
        name: string;
        sla_minutes: number;
        insert_allowed: number;
        unanswered: number;
      }[];

      return {
        ...base,
        type: "themes.list.result",
        themes: rows.map((row) => ({
          slug: row.slug,
          name: row.name,
          sla_minutes: row.sla_minutes,
          insert_allowed: row.insert_allowed === 1,
          unanswered: row.unanswered,
        })),
      };
    }

    case "compose.start": {
      try {
        const started = startCompose(db, String(message.item_id ?? ""), "human");
        return {
          ...base,
          type: "compose.start.result",
          ok: true,
          item_id: started.item.id,
          phone: started.phone,
          customer_name: started.customerName,
          body: started.body,
        };
      } catch (error) {
        const code = error instanceof OutboxError ? error.code : "internal";
        return { ...base, type: "compose.start.result", ok: false, reason: code };
      }
    }

    case "compose.finish": {
      try {
        const item = finishCompose(
          db,
          String(message.item_id ?? ""),
          message.ok === true,
          typeof message.reason === "string" ? message.reason : undefined,
          "human",
        );
        return { ...base, type: "compose.finish.result", ok: true, status: item.status };
      } catch (error) {
        const code = error instanceof OutboxError ? error.code : "internal";
        return { ...base, type: "compose.finish.result", ok: false, reason: code };
      }
    }

    case "mark_sent": {
      try {
        const evidence = message.evidence === "observed" ? "observed" : "manual";
        const item = markSentByHuman(db, String(message.item_id ?? ""), evidence, "human");
        return { ...base, type: "mark_sent.result", ok: true, status: item.status };
      } catch (error) {
        const code = error instanceof OutboxError ? error.code : "internal";
        return { ...base, type: "mark_sent.result", ok: false, reason: code };
      }
    }

    case "item.get": {
      const item = getItem(db, String(message.item_id ?? ""));
      return { ...base, type: "item.get.result", item };
    }

    default:
      return { ...base, type: "error", code: "unknown_type", message: `tipo: ${message.type}` };
  }
}

/** Loop do native host sobre stdin/stdout. */
export function runNativeHost(db: Database, stdin: Readable = process.stdin, stdout: Writable = process.stdout): void {
  let buffer = Buffer.alloc(0);

  stdin.on("data", (chunk: Buffer) => {
    buffer = Buffer.concat([buffer, Buffer.from(chunk)]);

    let decoded;
    try {
      decoded = decodeNative(buffer);
    } catch (error) {
      stdout.write(Buffer.from(encodeNative({ type: "error", code: "bad_frame", message: String(error) })));
      buffer = Buffer.alloc(0);
      return;
    }

    buffer = Buffer.from(decoded.rest);

    for (const message of decoded.messages) {
      const response = handleNativeMessage(db, message as Incoming);
      stdout.write(Buffer.from(encodeNative(response)));
    }
  });

  stdin.on("end", () => {
    db.close();
    if (stdout === process.stdout) {
      process.stdout.write("", () => process.exit(0));
    } else {
      process.exit(0);
    }
  });
}
