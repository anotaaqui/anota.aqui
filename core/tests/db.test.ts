import { describe, expect, test } from "bun:test";
import { makeTestDb, migrate, openDb } from "../src/db";
import { BUNDLED_MIGRATIONS } from "../src/migrations.bundled";

describe("db", () => {
  test("migra e semeia os 6 temas", () => {
    const db = makeTestDb();
    const themes = db.query("SELECT slug FROM themes ORDER BY slug").all() as { slug: string }[];
    expect(themes.map((row) => row.slug)).toEqual([
      "entrega",
      "pagamento",
      "pedido",
      "posvenda",
      "producao",
      "suporte",
    ]);

    const version = db.query("SELECT MAX(version) AS v FROM schema_migrations").get() as { v: number };
    expect(version.v).toBe(BUNDLED_MIGRATIONS.length);
    db.close();
  });

  test("migrar duas vezes é no-op", () => {
    const db = openDb(":memory:");
    expect(migrate(db)).toBe(BUNDLED_MIGRATIONS.length);
    expect(migrate(db)).toBe(0);
    db.close();
  });

  test("foreign keys ativas", () => {
    const db = makeTestDb();
    expect(() =>
      db
        .query("INSERT INTO orders (id, number, customer_id, channel, status, total_cents, created_at, updated_at) VALUES ('x', 999, 'nao-existe', 'panel', 'draft', 0, 1, 1)")
        .run(),
    ).toThrow();
    db.close();
  });
});
