# ADR 0005 — WhatsApp assistido com caixa por tema

**Status:** aceito

## Contexto

O valor do produto está em pagamento confirmado → cozinha → status. A conversa com o cliente é o trecho mais arriscado de automatizar e o de menor retorno imediato.

## Decisão

Toda mensagem ao cliente passa por uma caixa de saída particionada por tema (`pedido`, `pagamento`, `producao`, `entrega`, `suporte`, `posvenda`). O humano clica, o sistema copia e insere no campo da conversa certa, e o humano envia.

## Consequências

- Uma única saída auditável para todas as mensagens, inclusive status automáticos de pedido.
- Mensagem sai de "não respondida" apenas por ação humana ou detecção confirmada.
- Resposta do cliente abre um novo item `queued`, mantendo a semântica da fila.
- O agente pode redigir e enfileirar, mas nunca compor nem enviar.
