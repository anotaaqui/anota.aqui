# Contratos

Artefatos normativos entre componentes. São a fonte da verdade para registro de tools MCP, validação de entrada e testes de contrato.

- `mcp/outbox.tools.json` — caixa de saída e WhatsApp.

## Regras

1. Contrato mudou → nova versão do arquivo e entrada no `CHANGELOG`.
2. Todo `outputSchema` é testável; nenhum campo implícito.
3. `sideEffects` classifica a tool: `read` | `write` | `ui`.
4. **`exposedToAgent`** separa as superfícies:
   - `true` → registrada no servidor MCP (o modelo pode chamar);
   - `false` → só o operador, via extensão/native messaging. Nunca aparece em `tools/list`.
5. `whatsapp.*` é sempre `exposedToAgent: false`. O agente enfileira; o humano despacha.
6. Nenhuma tool, em nenhuma superfície, envia mensagem.

## Gates

- `python tools/validate.py` — estrutura, JSON Schema e `exposedToAgent`.
- `bun run check:contracts` — `src/mcp/tools.bundled.ts` em dia com o JSON.
