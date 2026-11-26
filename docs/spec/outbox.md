# Spec — Caixa de saída (WhatsApp assistido)

## Princípio

O sistema compõe e copia; o humano envia. Não existe caminho de envio no produto
(ADR 0001); a leitura é somente leitura (ADR 0014).

## Estados

| Estado | Significado | Conta em "não respondida"? |
|---|---|---|
| `queued` | aguardando despacho | sim |
| `inserting` | texto sendo preparado no console | sim |
| `inserted` | copiado para a área de transferência | não |
| `sent` | enviado pelo humano | não |
| `blocked` | bloqueado com motivo | sim |
| `canceled` | descartado pelo humano | não |
| `expired` | passou do prazo sem envio | não |

## Temas (MVP)

`pedido`, `pagamento`, `producao`, `entrega`, `suporte`, `posvenda`.

Cada tema tem SLA, prioridade, templates e a flag `insert_allowed`.

## Roteamento a partir do pedido

| Evento | Tema | Conteúdo |
|---|---|---|
| draft incompleto | `pedido` | esclarecimento de item/adicional/endereço |
| cotação/cobrança | `pagamento` | valor, Pix, pedido de comprovante |
| `paid_confirmed` | `producao` | confirmação de entrada na cozinha |
| atraso de produção | `producao` | aviso de atraso |
| `ready` / `out_for_delivery` | `entrega` | pronto / saiu para entrega |
| `delivered` | `posvenda` | feedback, cupom |
| mensagem livre do cliente | `suporte` | resposta |

## Sequência de composição

1. Humano clica em **Preparar e copiar**.
2. Core valida item, tema e telefone; adquire o lock global; marca `inserting`.
3. O console monta o texto e copia para a área de transferência.
4. Marca `inserted` e devolve o foco ao console.
5. Humano abre a conversa no WhatsApp Web, cola e revisa.
6. Humano aperta Enter.
7. Humano clica em **Marcar como enviada**; o item vira `sent` com evidência
   `manual`.
8. Lock liberado; próximo item permitido.

O console não localiza aba, não foca campo e não digita nada. A leitura via BiDi
é somente leitura.

## Códigos de bloqueio

`composer_not_empty` (texto pendente no console), `theme_locked`,
`already_inserted`, `expired`.

## Guardas

- **Single-flight**: uma composição por vez.
- Texto pendente no console não é sobrescrito sem confirmação.
- Resposta do cliente → novo `queued`, nunca reabre o arquivado.

## Privacidade

- Corpo da mensagem nunca entra em log; só `item_id` + hash.
- Corpo nunca entra em URL.
- Clipboard é só escrita; `clipboardRead` é proibido.
- Limpeza de clipboard é opcional e desligada por padrão.

## Aceite

1. Zero seletor de envio, zero `Enter` e zero clique no módulo do WhatsApp.
2. Texto pendente → não sobrescreve.
3. Preparar → `inserted`; marcar → `sent`; contador do tema cai.
4. Resposta do cliente → novo `queued` no tema correto.
5. Logs sem corpo.
6. Nenhum link de WhatsApp com texto pré-preenchido no código.
