import { describe, expect, test } from "bun:test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { makeTestDb } from "../src/db";
import { decodeNative, encodeNative } from "../src/native/frames";
import { handleNativeMessage } from "../src/native/host";
import { enqueue, ensureCustomer, getItem } from "../src/outbox/repo";
import { openReady } from "../src/runtime";

function setup() {
  const db = makeTestDb();
  const customer = ensureCustomer(db, { name: "Joao", phoneE164: "+55 11 99999-0000" });
  const item = enqueue(db, { theme: "producao", customerId: customer.id, body: "Entrou na cozinha." });
  return { db, customer, item };
}

describe("framing do native messaging", () => {
  test("codifica e decodifica várias mensagens", () => {
    const a = encodeNative({ type: "hello", id: 1 });
    const b = encodeNative({ type: "ping", id: 2 });

    const { messages, rest } = decodeNative(Buffer.concat([Buffer.from(a), Buffer.from(b)]));
    expect(messages).toHaveLength(2);
    expect(rest.length).toBe(0);
    expect((messages[0] as { type: string }).type).toBe("hello");
  });

  test("frame parcial fica no buffer", () => {
    const a = Buffer.from(encodeNative({ type: "hello" }));
    const { messages, rest } = decodeNative(a.subarray(0, a.length - 3));
    expect(messages).toHaveLength(0);
    expect(rest.length).toBe(a.length - 3);
  });
});

describe("native host", () => {
  test("hello responde ready com versão", () => {
    const { db } = setup();
    const response = handleNativeMessage(db, { id: 1, type: "hello" }) as Record<string, unknown>;
    expect(response.type).toBe("ready");
    expect(String(response.version)).toContain("0.1.0-dev");
    expect(response.capabilities).toContain("compose.start");
    db.close();
  });

  test("ciclo compose start → finish → mark_sent", () => {
    const { db, item } = setup();

    const start = handleNativeMessage(db, { id: 2, type: "compose.start", item_id: item.id }) as any;
    expect(start.ok).toBe(true);
    expect(start.body).toContain("cozinha");
    expect(getItem(db, item.id)?.status).toBe("inserting");

    const finish = handleNativeMessage(db, { id: 3, type: "compose.finish", item_id: item.id, ok: true }) as any;
    expect(finish.ok).toBe(true);
    expect(finish.status).toBe("inserted");

    const sent = handleNativeMessage(db, { id: 4, type: "mark_sent", item_id: item.id, evidence: "manual" }) as any;
    expect(sent.status).toBe("sent");
    db.close();
  });

  test("item já inserido não recompõe", () => {
    const { db, item } = setup();
    handleNativeMessage(db, { type: "compose.start", item_id: item.id });
    handleNativeMessage(db, { type: "compose.finish", item_id: item.id, ok: true });

    const again = handleNativeMessage(db, { type: "compose.start", item_id: item.id }) as any;
    expect(again.ok).toBe(false);
    expect(again.reason).toBe("invalid_state");
    db.close();
  });

  test("tipo desconhecido retorna erro", () => {
    const { db } = setup();
    const response = handleNativeMessage(db, { type: "hack" }) as any;
    expect(response.type).toBe("error");
    expect(response.code).toBe("unknown_type");
    db.close();
  });

  test("transporte real sobre stdio", async () => {
    const dir = mkdtempSync(join(tmpdir(), "anota-native-"));
    const dbPath = join(dir, "anota.sqlite");

    const db = openReady(dbPath);
    const customer = ensureCustomer(db, { name: "Joao", phoneE164: "+55 11 99999-0000" });
    const item = enqueue(db, { theme: "producao", customerId: customer.id, body: "No forno." });
    db.close();

    const proc = Bun.spawn([process.execPath, "run", "src/cli/native-main.ts"], {
      cwd: join(import.meta.dir, ".."),
      env: { ...process.env, ANOTA_DB: dbPath } as Record<string, string>,
      stdin: "pipe",
      stdout: "pipe",
      stderr: "pipe",
    });

    proc.stdin.write(encodeNative({ id: 1, type: "hello" }));
    proc.stdin.write(encodeNative({ id: 2, type: "compose.start", item_id: item.id }));
    proc.stdin.end();

    const raw = Buffer.from(await new Response(proc.stdout).arrayBuffer());
    const code = await proc.exited;

    expect(code).toBe(0);
    const { messages } = decodeNative(raw);
    expect(messages).toHaveLength(2);
    expect((messages[0] as any).type).toBe("ready");
    expect((messages[1] as any).ok).toBe(true);

    const check = openReady(dbPath);
    expect(getItem(check, item.id)?.status).toBe("inserting");
    check.close();
  });
});
