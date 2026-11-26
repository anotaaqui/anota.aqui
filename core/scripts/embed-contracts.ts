import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const ROOT = join(import.meta.dir, "..");
const CONTRACT = join(ROOT, "..", "contracts", "mcp", "outbox.tools.json");
const TARGET = join(ROOT, "src", "mcp", "tools.bundled.ts");

interface ToolContract {
  name: string;
  description: string;
  inputSchema: unknown;
  sideEffects: string;
  exposedToAgent: boolean;
  availableWhen?: string;
}

/**
 * Gera o módulo de tools que o MCP registra. Só entram as ferramentas
 * `exposedToAgent: true`; as de operador (compose/mark_sent) nunca chegam
 * ao modelo. O contrato JSON é a fonte da verdade.
 */
export function renderAgentTools(): string {
  const doc = JSON.parse(readFileSync(CONTRACT, "utf8")) as { tools: ToolContract[] };

  for (const tool of doc.tools) {
    if (typeof tool.exposedToAgent !== "boolean") {
      throw new Error(`tool ${tool.name} sem exposedToAgent`);
    }
    if (tool.exposedToAgent && tool.name.startsWith("whatsapp.")) {
      throw new Error(`tool de operador exposta ao agente: ${tool.name}`);
    }
  }

  const agentTools = doc.tools
    .filter((tool) => tool.exposedToAgent)
    .map((tool) => ({
      name: tool.name,
      description: tool.description,
      inputSchema: tool.inputSchema,
      sideEffects: tool.sideEffects,
      ...(tool.availableWhen ? { availableWhen: tool.availableWhen } : {}),
    }));

  return [
    "// GERADO por scripts/embed-contracts.ts — não editar à mão.",
    `export const AGENT_TOOLS = ${JSON.stringify(agentTools, null, 2)} as const;`,
    "",
  ].join("\n");
}

if (import.meta.main) {
  writeFileSync(TARGET, renderAgentTools());
  console.log(`tools do agente embutidas: ${TARGET}`);
}
