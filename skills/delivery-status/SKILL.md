---
name: Status de entrega
description: Gera mensagens de produção, saída para entrega e pós-venda a partir do estado do pedido.
---

# Status de entrega

## Mapa de evento → tema

| Evento | Tema | Texto base |
| --- | --- | --- |
| pedido confirmado | `producao` | "Seu pedido entrou na cozinha." |
| atraso | `producao` | "Estamos com um pequeno atraso; já estamos priorizando." |
| pronto | `entrega` | "Seu pedido está pronto." |
| saiu para entrega | `entrega` | "Seu pedido saiu para entrega." |
| entregue | `posvenda` | "Como foi? Sua opinião ajuda a melhorar." |

## Passos

1. Identifique o pedido e o cliente.
2. Monte o texto com número do pedido e, se houver, previsão real.
3. `outbox.enqueue` no tema correto, com `order_id`.
4. Confirme ao operador que o item está na fila — **não** que a mensagem foi enviada.

## Limites

- Um item por evento; não repita status já comunicado.
- Sem emoji em excesso; texto curto, direto, sem promessa que a cozinha não deu.
- Acompanhamento de entrega é manual no MVP; não invente rastreio.
