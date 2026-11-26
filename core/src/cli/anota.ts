#!/usr/bin/env bun
/**
 * Entrypoint do companion. Também é o alvo do binário único
 * (bun build --compile), por isso não importa nada que dependa de cwd.
 */
import { migrate, openDb, type Migration } from "../db";
import { runMcpServer } from "../mcp/server";
import { BUNDLED_MIGRATIONS } from "../migrations.bundled";
import { listUnanswered } from "../outbox/repo";
import { openReady } from "../runtime";
import { PRODUCT_NAME, PRODUCT_VERSION } from "../version";

const MIGRATIONS: Migration[] = BUNDLED_MIGRATIONS;

const USAGE = `anota.aqui core ${PRODUCT_VERSION}

uso:
  anota version
  anota mcp
  anota migrate [db]
  anota themes  [db]
  anota outbox  [db] [tema]

db padrão: data/anota.sqlite`;

function print(value: unknown): void {
  console.log(JSON.stringify(value, null, 2));
}

function openReady(path: string) {
  const db = openDb(path);
  migrate(db, MIGRATIONS);
  return db;
}

const [command, ...args] = process.argv.slice(2);

switch (command) {
  case "version": {
    print({ product: PRODUCT_NAME, version: PRODUCT_VERSION, runtime: `bun ${Bun.version}` });
    break;
  }

  case "migrate": {
    const path = args[0] ?? "data/anota.sqlite";
    const db = openDb(path);
    const applied = migrate(db, MIGRATIONS);
    const version = db.query("SELECT MAX(version) AS v FROM schema_migrations").get() as { v: number | null };
    print({ db: path, applied, schema_version: version.v });
    db.close();
    break;
  }

  case "mcp": {
    runMcpServer(openReady());
    break;
  }

  case "themes": {
    const path = args[0] ?? "data/anota.sqlite";
    const db = openReady(path);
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

    print(
      rows.map((row) => ({
        slug: row.slug,
        name: row.name,
        sla_minutes: row.sla_minutes,
        insert_allowed: row.insert_allowed === 1,
        unanswered: row.unanswered,
      })),
    );
    db.close();
    break;
  }

  case "outbox": {
    const path = args[0] ?? "data/anota.sqlite";
    const theme = args[1];
    const db = openReady(path);
    const items = listUnanswered(db, theme);
    print(
      items.map((item) => ({
        id: item.id,
        theme: item.theme,
        status: item.status,
        priority: item.priority,
        created_at: item.created_at,
        body: item.body,
      })),
    );
    db.close();
    break;
  }

  default: {
    console.error(USAGE);
    process.exit(2);
  }
}
