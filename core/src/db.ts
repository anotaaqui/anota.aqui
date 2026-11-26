import { Database } from "bun:sqlite";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

const HERE = import.meta.dir;

export const SCHEMA_DIR = join(HERE, "..", "schema");

export type Db = Database;

export interface Migration {
  version: number;
  file: string;
  sql: string;
}

/** Abre o banco com as pragmas do produto. */
export function openDb(path = ":memory:"): Database {
  const db = new Database(path, { create: true });
  db.exec("PRAGMA foreign_keys = ON;");
  db.exec("PRAGMA busy_timeout = 5000;");
  if (path !== ":memory:") {
    db.exec("PRAGMA journal_mode = WAL;");
  }
  return db;
}

/** Lê as migrações do disco (desenvolvimento, testes e CLI). */
export function loadMigrations(schemaDir = SCHEMA_DIR): Migration[] {
  return readdirSync(schemaDir)
    .filter((name) => name.endsWith(".sql"))
    .sort()
    .map((file) => {
      const version = Number.parseInt(file.split("_")[0] ?? "", 10);
      if (!Number.isFinite(version)) throw new Error(`migração sem versão numérica: ${file}`);
      return { version, file, sql: readFileSync(join(schemaDir, file), "utf8") };
    });
}

/**
 * Aplica as migrações pendentes.
 * No binário compilado, passe `BUNDLED_MIGRATIONS`.
 */
export function migrate(db: Database, migrations: Migration[] = loadMigrations()): number {
  const hasTable = db
    .query("SELECT 1 AS ok FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'")
    .get() as { ok: number } | null;

  const applied = new Set<number>();
  if (hasTable) {
    const rows = db.query("SELECT version FROM schema_migrations").all() as { version: number }[];
    for (const row of rows) applied.add(row.version);
  }

  let count = 0;
  for (const migration of [...migrations].sort((a, b) => a.version - b.version)) {
    if (applied.has(migration.version)) continue;
    db.exec(migration.sql);
    applied.add(migration.version);
    count += 1;
  }

  return count;
}

/** Atalho para testes: banco em memória já migrado. */
export function makeTestDb(): Database {
  const db = openDb(":memory:");
  migrate(db);
  return db;
}
