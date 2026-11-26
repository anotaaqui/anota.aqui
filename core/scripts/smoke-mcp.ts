#!/usr/bin/env bun
/**
 * Smoke test do binário compilado no modo MCP (stdio, JSON por linha).
 *
 * Uso: bun run scripts/smoke-mcp.ts [caminho-do-exe]
 */
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const exe = process.argv[2] ?? "dist/anota-core.exe";
const dir = mkdtempSync(join(tmpdir(), "anota-smoke-mcp-"));
const dbPath = join(dir, "anota.sqlite");

const proc = Bun.spawn([exe, "mcp"], {
  env: { ...process.env, ANOTA_DB: dbPath } as Record<string, string>,
  stdin: "pipe",
  stdout: "pipe",
  stderr: "pipe",
});

const send = (value: unknown) => proc.stdin.write(`${JSON.stringify(value)}\n`);

send({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2024-11-05" } });
send({
  jsonrpc: "2.0",
  id: 2,
  method: "tools/call",
  params: { name: "customers.ensure", arguments: { name: "Joao", phone_e164: "+55 11 99999-0000" } },
});
send({ jsonrpc: "2.0", id: 3, method: "tools/list" });
proc.stdin.end();

const output = await new Response(proc.stdout).text();
const exit = await proc.exited;

const responses = output
  .trim()
  .split("\n")
  .filter(Boolean)
  .map((line) => JSON.parse(line));

const tools = responses.find((r) => r.id === 3)?.result?.tools ?? [];
const names = tools.map((tool: { name: string }) => tool.name);
const customerText = responses.find((r) => r.id === 2)?.result?.content?.[0]?.text ?? "";

console.log(
  JSON.stringify(
    {
      exe,
      exit,
      protocol: responses.find((r) => r.id === 1)?.result?.protocolVersion,
      tools: names,
      customer: customerText ? JSON.parse(customerText) : null,
    },
    null,
    2,
  ),
);

const ok =
  exit === 0 &&
  names.includes("outbox.enqueue") &&
  !names.includes("whatsapp.compose") &&
  customerText.includes("customer_id");

if (!ok) {
  console.error("smoke do MCP falhou");
  process.exit(1);
}
