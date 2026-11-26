---
name: Fluxo de pagamento
description: Prepara a mensagem de confirmação e a entrada na cozinha depois que o humano confirma o pagamento.
---

# Fluxo de pagamento

A confirmação de pagamento é **humana** (gate do operador). O agente prepara o texto, nunca confirma sozinho.

## Quando o pagamento está pendente

1. Enfileire no tema `pagamento`: valor, forma (Pix/dinheiro/cartão) e pedido de comprovante.
2. Use `outbox.enqueue` com `order_id` para rastreabilidade.
3. Se o operador disser que o comprovante chegou, **não** marque como pago: apenas prepare a próxima mensagem.

## Quando o operador confirma o pagamento

1. Enfileire no tema `producao`: "Pagamento confirmado! Seu pedido entrou na cozinha."
2. Se houver previsão, inclua em minutos — nunca invente um número.
3. Registre no texto o número do pedido.

## Limites

- Dinheiro só se move com humano: `paid_confirmed`, `canceled` e `refunded` são transições humanas no core.
- Nunca afirme "pagamento aprovado" antes da confirmação do operador.
- Não peça dados de cartão por mensagem.
