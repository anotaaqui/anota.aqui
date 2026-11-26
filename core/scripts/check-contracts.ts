import { readFileSync } from "node:fs";
import { join } from "node:path";
import { renderAgentTools } from "./embed-contracts";

const target = join(import.meta.dir, "..", "src", "mcp", "tools.bundled.ts");
const expected = renderAgentTools();
const actual = readFileSync(target, "utf8");

if (actual !== expected) {
  console.error("tools.bundled.ts está defasado. Rode: bun run embed:contracts");
  process.exit(1);
}

console.log("tools do agente em dia");
