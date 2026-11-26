---
name: Triagem da caixa de saída
description: Revisa itens não respondidos por tema, prioriza por SLA e propõe respostas sem nunca enviar.
---

# Triagem da caixa de saída

Use quando o operador pedir "o que está pendente", "o que venceu" ou "revise a fila".

## Passos

1. `themes.list` — veja contagem por tema e SLA.
2. `outbox.list` sem `status` — devolve `queued` + `blocked` (não respondidas).
3. Ordene mentalmente por `priority` e tempo na fila; destaque o que passou do SLA.
4. Para cada item:
   - texto ruim ou incompleto → `outbox.edit`
   - item sem sentido ou duplicado → `outbox.cancel` com motivo
   - item bom → deixe como está; o operador despacha no painel
5. Resuma em uma linha por tema: pendentes, vencidos e o próximo a despachar.

## Limites

- **Nunca envie.** Não existe ferramenta de envio; o sistema apenas compõe.
- Não invente prazo, valor ou desconto. Preço vem do core.
- Não crie item em tema diferente do que o pedido indica.
- Se faltar dado do cliente, peça `customers.ensure` antes de enfileirar.
