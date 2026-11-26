import { afterAll, describe, expect, test } from "bun:test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { makeTestDb } from "../src/db";
import { handleRequest, type JsonRpcResponse } from "../src/mcp/server";

const dirs: string[] = [];

afterAll(() => {
  // diretórios temporários são pequenos; o SO limpa
});

function resultOf(response: JsonRpcResponse | null): any {
  if (!response || response.error) throw new Error(JSON.stringify(response?.error));
  return response.result;
}

function callTool(db: ReturnType<typeof makeTestDb>, name: string, args: Record<string, unknown>) {
  const response = handleRequest(db, {
    jsonrpc: "2.0",
    id: 99,
    method: "tools/call",
    params: { name, arguments: args },
  });
  const result = resultOf(response);
  const text = result.content[0].text as string;
  return { isError: Boolean(result.isError), data: result.isError ? text : JSON.parse(text) };
}

describe("servidor MCP", () => {
  test("initialize negocia protocolo", () => {
    const db = makeTestDb();
    const result = resultOf(
      handleRequest(db, {
        jsonrpc: "2.0",
        id: 1,
        method: "initialize",
        params: { protocolVersion: "2025-03-26" },
      }),
    );
    expect(result.protocolVersion).toBe("2025-03-26");
    expect(result.capabilities.tools).toBeDefined();
    expect(result.serverInfo.name).toContain("anota.aqui");
    db.close();
  });

  test("tools/list só expõe ferramentas do agente", () => {
    const db = makeTestDb();
    const result = resultOf(handleRequest(db, { jsonrpc: "2.0", id: 2, method: "tools/list" }));
    const names = result.tools.map((tool: { name: string }) => tool.name);

    expect(names).toContain("outbox.enqueue");
    expect(names).toContain("customers.ensure");
    expect(names).toContain("themes.list");
    expect(names).not.toContain("whatsapp.compose");
    expect(names).not.toContain("whatsapp.mark_sent");
    db.close();
  });

  test("fluxo cliente → enfileirar → listar", () => {
    const db = makeTestDb();

    const customer = callTool(db, "customers.ensure", { name: "Joao", phone_e164: "+55 11 99999-0000" });
    expect(customer.isError).toBe(false);
    expect(customer.data.customer_id).toBeTruthy();

    const item = callTool(db, "outbox.enqueue", {
      theme: "entrega",
      customer_id: customer.data.customer_id,
      body: "Seu pedido saiu para entrega.",
    });
    expect(item.data.status).toBe("queued");

    const list = callTool(db, "outbox.list", {});
    expect(list.data.items).toHaveLength(1);
    expect(list.data.items[0].theme).toBe("entrega");

    const themes = callTool(db, "themes.list", {});
    const entrega = themes.data.themes.find((theme: { slug: string }) => theme.slug === "entrega");
    expect(entrega.unanswered).toBe(1);
    db.close();
  });

  test("ferramenta de operador é recusada no MCP", () => {
    const db = makeTestDb();
    const response = handleRequest(db, {
      jsonrpc: "2.0",
      id: 3,
      method: "tools/call",
      params: { name: "whatsapp.compose", arguments: { item_id: "x" } },
    });

    expect(response?.error?.code).toBe(-32602);
    db.close();
  });

  test("método desconhecido retorna -32601", () => {
    const db = makeTestDb();
    const response = handleRequest(db, { jsonrpc: "2.0", id: 4, method: "nope" });
    expect(response?.error?.code).toBe(-32601);
    db.close();
  });

  test("transporte stdio responde initialize e tools/list", async () => {
    const dir = mkdtempSync(join(tmpdir(), "anota-mcp-"));
    dirs.push(dir);
    const dbPath = join(dir, "anota.sqlite");

    const proc = Bun.spawn([process.execPath, "run", "src/mcp/server.ts"], {
      cwd: join(import.meta.dir, ".."),
      env: { ...process.env, ANOTA_DB: dbPath } as Record<string, string>,
      stdin: "pipe",
      stdout: "pipe",
      stderr: "pipe",
    });

    proc.stdin.write(
      `${JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2024-11-05" } })}\n`,
    );
    proc.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/list" })}\n`);
    proc.stdin.end();

    const output = await new Response(proc.stdout).text();
    const code = await proc.exited;

    expect(code).toBe(0);
    expect(output).toContain('"protocolVersion":"2024-11-05"');
    expect(output).toContain("outbox.enqueue");
    expect(output).not.toContain("whatsapp.compose");
  });
});
