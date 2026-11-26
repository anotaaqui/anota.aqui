import { readFileSync } from "node:fs";
import { join } from "node:path";
import { renderMigrations } from "./embed-migrations";

const target = join(import.meta.dir, "..", "src", "migrations.bundled.ts");
const expected = renderMigrations();
const actual = readFileSync(target, "utf8");

if (actual !== expected) {
  console.error("migrations.bundled.ts está defasado. Rode: bun run embed:migrations");
  process.exit(1);
}

console.log("migrações embutidas em dia");
