import { mkdirSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

/** Caminho único do banco, compartilhado por MCP e servidor local. */
export function resolveDbPath(): string {
  const explicit = process.env.ANOTA_DB;
  if (explicit && explicit.trim()) return explicit;

  if (process.platform === "win32") {
    const base = process.env.LOCALAPPDATA ?? join(homedir(), "AppData", "Local");
    return join(base, "anota.aqui", "anota.sqlite");
  }

  const base = process.env.XDG_DATA_HOME ?? join(homedir(), ".local", "share");
  return join(base, "anota.aqui", "anota.sqlite");
}

export function ensureParent(path: string): void {
  if (path === ":memory:") return;
  mkdirSync(dirname(path), { recursive: true });
}
