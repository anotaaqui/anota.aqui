# Contratos

Artefatos normativos entre componentes. São a fonte da verdade para registro de tools MCP, validação de entrada e testes de contrato.

- `mcp/outbox.tools.json` — caixa de saída e WhatsApp. **Nenhuma tool envia mensagem.**

## Regras

1. Contrato mudou → nova versão do arquivo e entrada no `CHANGELOG`.
2. Todo `outputSchema` é testável; nenhum campo implícito.
3. `sideEffects` classifica a tool: `read` | `write` | `ui`. `ui` exige gesto humano e não pode ser chamada por agente.
4. Tools de impressão, pagamento e pedido entram em contratos próprios (F1).
