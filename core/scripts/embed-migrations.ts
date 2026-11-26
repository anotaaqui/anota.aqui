import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const ROOT = join(import.meta.dir, "..");
const SCHEMA = join(ROOT, "schema");
const TARGET = join(ROOT, "src", "migrations.bundled.ts");

/**
 * Lê as migrações do disco e devolve o conteúdo do módulo que será embutido
 * no binário único. O binário compilado não tem acesso ao diretório schema/.
 */
export function renderMigrations(): string {
  const files = readdirSync(SCHEMA)
    .filter((name) => name.endsWith(".sql"))
    .sort();

  const entries = files.map((file) => {
    const version = Number.parseInt(file.split("_")[0] ?? "", 10);
    if (!Number.isFinite(version)) throw new Error(`migração sem versão numérica: ${file}`);
    return {
      version,
      file,
      sql: readFileSync(join(SCHEMA, file), "utf8"),
    };
  });

  return [
    "// GERADO por scripts/embed-migrations.ts — não editar à mão.",
    'import type { Migration } from "./db";',
    "",
    `export const BUNDLED_MIGRATIONS: Migration[] = ${JSON.stringify(entries, null, 2)};`,
    "",
  ].join("\n");
}

if (import.meta.main) {
  writeFileSync(TARGET, renderMigrations());
  console.log(`migrações embutidas: ${TARGET}`);
}
