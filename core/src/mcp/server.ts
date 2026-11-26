import type { Database } from "bun:sqlite";
import { AGENT_TOOLS } from "./tools.bundled";
import {
  OutboxError,
  cancelItem,
  editBody,
  enqueue,
  ensureCustomer,
  getItem,
  listByStatus,
  listUnanswered,
  type OutboxItemRow,
} from "../outbox/repo";
import { openReady } from "../runtime";
import { PRODUCT_NAME, PRODUCT_VERSION } from "../version";

const SUPPORTED_PROTOCOLS = new Set(["2024-11-05", "2025-03-26", "2025-06-18"]);
const DEFAULT_PROTOCOL = "2024-11-05";

type JsonRpcId = string | number | null;

export interface JsonRpcRequest {
  jsonrpc: "2.0";
  id?: JsonRpcId;
  method: string;
  params?: Record<string, unknown>;
}

export interface JsonRpcResponse {
  jsonrpc: "2.0";
  id: JsonRpcId;
  result?: unknown;
  error?: { code: number; message: string };
}

function ok(id: JsonRpcId, result: unknown): JsonRpcResponse {
  return { jsonrpc: "2.0", id, result };
}

function fail(id: JsonRpcId, code: number, message: string): JsonRpcResponse {
  return { jsonrpc: "2.0", id, error: { code, message } };
}

function mapItem(item: OutboxItemRow) {
  return {
    id: item.id,
    theme: item.theme,
    customer_id: item.customer_id,
    order_id: item.order_id,
    status: item.status,
    priority: item.priority,
    body: item.body,
    blocked_reason: item.blocked_reason,
    created_at: item.created_at,
    inserted_at: item.inserted_at,
    sent_at: item.sent_at,
  };
}

type Handler = (db: Database, args: Record<string, unknown>) => unknown;

const HANDLERS: Record<string, Handler> = {
  "customers.ensure": (db, args) => {
    const phone = String(args.phone_e164 ?? "");
    const customer = ensureCustomer(db, {
      name: typeof args.name === "string" ? args.name : undefined,
      phoneE164: phone,
    });
    return { customer_id: customer.id, phone_e164: customer.phone_e164 };
  },

  "outbox.enqueue": (db, args) => {
    const item = enqueue(db, {
      theme: String(args.theme ?? ""),
      customerId: String(args.customer_id ?? ""),
      body: String(args.body ?? ""),
      orderId: typeof args.order_id === "string" ? args.order_id : undefined,
      priority: typeof args.priority === "number" ? args.priority : undefined,
      runId: typeof args.run_id === "string" ? args.run_id : undefined,
      actor: "agent",
    });
    return { item_id: item.id, status: item.status };
  },

  "outbox.list": (db, args) => {
    const theme = typeof args.theme === "string" ? args.theme : undefined;
    const status = typeof args.status === "string" ? (args.status as OutboxItemRow["status"]) : undefined;
    const customerId = typeof args.customer_id === "string" ? args.customer_id : undefined;
    const limit = Math.min(Math.max(Number(args.limit ?? 50), 1), 200);

    let items = status ? listByStatus(db, status, theme) : listUnanswered(db, theme);
    if (customerId) items = items.filter((item) => item.customer_id === customerId);
    return { items: items.slice(0, limit).map(mapItem) };
  },

  "outbox.edit": (db, args) => {
    const item = editBody(db, String(args.item_id ?? ""), String(args.body ?? ""), { actor: "agent" });
    return { item_id: item.id, status: item.status };
  },

  "outbox.cancel": (db, args) => {
    const item = cancelItem(db, String(args.item_id ?? ""), String(args.reason ?? "cancelado"), {
      actor: "agent",
    });
    return { item_id: item.id, status: item.status };
  },

  "themes.list": (db) => {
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
      themes: rows.map((row) => ({
        slug: row.slug,
        name: row.name,
        sla_minutes: row.sla_minutes,
        insert_allowed: row.insert_allowed === 1,
        unanswered: row.unanswered,
      })),
    };
  },
};

/** Processa uma requisição JSON-RPC. Exportado para testes. */
export function handleRequest(db: Database, request: JsonRpcRequest): JsonRpcResponse | null {
  const id = request.id ?? null;

  switch (request.method) {
    case "initialize": {
      const requested = request.params?.protocolVersion;
      const protocolVersion =
        typeof requested === "string" && SUPPORTED_PROTOCOLS.has(requested) ? requested : DEFAULT_PROTOCOL;
      return ok(id, {
        protocolVersion,
        capabilities: { tools: { listChanged: false } },
        serverInfo: { name: `${PRODUCT_NAME} core`, version: PRODUCT_VERSION },
      });
    }

    case "notifications/initialized":
      return null;

    case "ping":
      return ok(id, {});

    case "tools/list":
      return ok(id, {
        tools: AGENT_TOOLS.filter((tool) => Boolean(HANDLERS[tool.name])).map((tool) => ({
          name: tool.name,
          description: tool.description,
          inputSchema: tool.inputSchema,
        })),
      });

    case "tools/call": {
      const name = String(request.params?.name ?? "");
      const args = (request.params?.arguments ?? {}) as Record<string, unknown>;

      const known = AGENT_TOOLS.some((tool) => tool.name === name);
      if (!known) {
        return fail(id, -32602, `tool desconhecida ou restrita ao operador: ${name}`);
      }

      const handler = HANDLERS[name];
      if (!handler) return fail(id, -32603, `handler ausente: ${name}`);

      try {
        const data = handler(db, args);
        return ok(id, {
          content: [{ type: "text", text: JSON.stringify(data, null, 2) }],
          isError: false,
        });
      } catch (error) {
        const message = error instanceof OutboxError ? `${error.code}: ${error.message}` : String(error);
        return ok(id, {
          content: [{ type: "text", text: message }],
          isError: true,
        });
      }
    }

    default:
      return fail(id, -32601, `método não suportado: ${request.method}`);
  }
}

/** Loop stdio do MCP (uma mensagem JSON por linha). */
export function runMcpServer(db: Database): void {
  const decoder = new TextDecoder();
  let buffer = "";

  const write = (response: JsonRpcResponse | null) => {
    if (response) process.stdout.write(`${JSON.stringify(response)}\n`);
  };

  process.stdin.on("data", (chunk: Buffer) => {
    buffer += decoder.decode(chunk, { stream: true });

    let index = buffer.indexOf("\n");
    while (index >= 0) {
      const line = buffer.slice(0, index).trim();
      buffer = buffer.slice(index + 1);

      if (line) {
        try {
          const request = JSON.parse(line) as JsonRpcRequest;
          write(handleRequest(db, request));
        } catch {
          write(fail(null, -32700, "JSON inválido"));
        }
      }

      index = buffer.indexOf("\n");
    }
  });

  process.stdin.on("end", () => {
    db.close();
    process.stdout.write("", () => process.exit(0));
  });
}

if (import.meta.main) {
  const db = openReady();
  runMcpServer(db);
}
