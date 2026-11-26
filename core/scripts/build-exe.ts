#!/usr/bin/env bun
/**
 * Compila os dois binários do companion e publica os SHA256:
 *   anota-core.exe   — CLI + servidor MCP (stdio)
 *   anota-native.exe — native messaging host (Firefox)
 *
 * Migrações e contratos são embutidos: o binário não lê o repositório.
 */
import { $ } from "bun";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { renderMigrations } from "./embed-migrations";
import { renderAgentTools } from "./embed-contracts";

const ROOT = join(import.meta.dir, "..");
const target = process.env.ANOTA_TARGET ?? "bun-windows-x64";
const ext = target.includes("windows") ? ".exe" : "";

mkdirSync(join(ROOT, "dist"), { recursive: true });
writeFileSync(join(ROOT, "src", "migrations.bundled.ts"), renderMigrations());
writeFileSync(join(ROOT, "src", "mcp", "tools.bundled.ts"), renderAgentTools());

const builds = [
  { entry: "src/cli/anota.ts", name: `anota-core${ext}` },
  { entry: "src/cli/native-main.ts", name: `anota-native${ext}` },
];

const sums: string[] = [];
const result: Record<string, unknown>[] = [];

for (const build of builds) {
  const outfile = `dist/${build.name}`;
  console.log(`compilando ${build.entry} -> ${outfile}`);
  await $`${process.execPath} build --compile --minify --target=${target} ${build.entry} --outfile ${outfile}`;

  const bytes = readFileSync(join(ROOT, outfile));
  const sha256 = createHash("sha256").update(bytes).digest("hex");
  const size = statSync(join(ROOT, outfile)).size;

  sums.push(`${sha256}  ${build.name}`);
  result.push({ outfile, bytes: size, sha256 });
}

writeFileSync(join(ROOT, "dist", "SHA256SUMS"), `${sums.join("\n")}\n`);

console.log(JSON.stringify({ target, builds: result, checksums: "dist/SHA256SUMS" }, null, 2));
