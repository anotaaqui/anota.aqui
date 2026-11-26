import type { Database } from "bun:sqlite";
import { migrate, openDb, type Migration } from "./db";
import { BUNDLED_MIGRATIONS } from "./migrations.bundled";
import { ensureParent, resolveDbPath } from "./paths";

const MIGRATIONS: Migration[] = BUNDLED_MIGRATIONS;

/** Abre o banco do produto (caminho padrão ou ANOTA_DB) já migrado. */
export function openReady(path = resolveDbPath()): Database {
  ensureParent(path);
  const db = openDb(path);
  migrate(db, MIGRATIONS);
  return db;
}

export { resolveDbPath };
