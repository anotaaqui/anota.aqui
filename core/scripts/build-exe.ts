#!/usr/bin/env bun
/**
 * Compila o companion em um binário único e publica o SHA256.
 *
 * As migrações são embutidas antes da compilação, porque o binário não tem
 * acesso ao diretório schema/ em tempo de execução.
 *
 * Uso:
 *   bun run build:exe
 *   ANOTA_TARGET=bun-linux-x64 bun run build:exe
 */
import { $ } from "bun";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { renderMigrations } from "./embed-migrations";

const ROOT = join(import.meta.dir, "..");
const target = process.env.ANOTA_TARGET ?? "bun-windows-x64";
const filename = target.includes("windows") ? "anota-core.exe" : "anota-core";
const outfile = `dist/${filename}`;

mkdirSync(join(ROOT, "dist"), { recursive: true });
writeFileSync(join(ROOT, "src", "migrations.bundled.ts"), renderMigrations());

console.log(`compilando ${target} -> ${outfile}`);
await $`${process.execPath} build --compile --minify --target=${target} src/cli/anota.ts --outfile ${outfile}`;

const bytes = readFileSync(join(ROOT, outfile));
const sha256 = createHash("sha256").update(bytes).digest("hex");
const bytesize = statSync(join(ROOT, outfile)).size;

writeFileSync(join(ROOT, "dist", "SHA256SUMS"), `${sha256}  ${filename}\n`);

console.log(
  JSON.stringify(
    {
      outfile,
      target,
      bytes: bytesize,
      sha256,
      checksums: "dist/SHA256SUMS",
    },
    null,
    2,
  ),
);
