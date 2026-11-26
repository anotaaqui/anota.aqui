#!/usr/bin/env bun
/**
 * Smoke test do binário compilado do native host.
 * Cria um banco temporário com um item e conversa com o .exe por framing real.
 *
 * Uso: bun run scripts/smoke-native.ts [caminho-do-exe]
 */
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { decodeNative, encodeNative } from "../src/native/frames";
import { ensureCustomer, enqueue, getItem } from "../src/outbox/repo";
import { openReady } from "../src/runtime";

const exe = process.argv[2] ?? "dist/anota-native.exe";
const dir = mkdtempSync(join(tmpdir(), "anota-smoke-native-"));
const dbPath = join(dir, "anota.sqlite");

const db = openReady(dbPath);
const customer = ensureCustomer(db, { name: "Joao", phoneE164: "+55 11 99999-0000" });
const item = enqueue(db, { theme: "producao", customerId: customer.id, body: "Smoke: no forno." });
db.close();

const proc = Bun.spawn([exe], {
  env: { ...process.env, ANOTA_DB: dbPath } as Record<string, string>,
  stdin: "pipe",
  stdout: "pipe",
  stderr: "pipe",
});

proc.stdin.write(encodeNative({ id: 1, type: "hello" }));
proc.stdin.write(encodeNative({ id: 2, type: "compose.start", item_id: item.id }));
proc.stdin.end();

const raw = Buffer.from(await new Response(proc.stdout).arrayBuffer());
const exit = await proc.exited;
const { messages } = decodeNative(raw);

const check = openReady(dbPath);
const status = getItem(check, item.id)?.status;
check.close();

console.log(JSON.stringify({ exe, exit, messages, status }, null, 2));

if (exit !== 0 || status !== "inserting" || messages.length !== 2) {
  console.error("smoke do native host falhou");
  process.exit(1);
}
