# Spec — Caixa de saída (WhatsApp assistido)

## Princípio

O sistema compõe; o humano envia. Não existe caminho de envio no produto (ADR 0001).

## Estados

| Estado | Significado | Conta em "não respondida"? |
|---|---|---|
| `queued` | aguardando despacho | sim |
| `inserting` | lock adquirido, composição em curso | sim |
| `inserted` | copiado e escrito no campo | não |
| `sent` | enviado pelo humano (ou confirmado) | não |
| `blocked` | bloqueado com motivo | sim |
| `canceled` | descartado pelo humano | não |
| `expired` | passou do prazo sem envio | não |

## Temas (MVP)

`pedido`, `pagamento`, `producao`, `entrega`, `suporte`, `posvenda`.

Cada tema tem SLA, prioridade, templates e a flag `insert_allowed` (permite "somente clipboard").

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

1. Humano clica no card.
2. Core valida item, tema e telefone; adquire o lock global; marca `inserting`.
3. Core → extensão (native messaging): `{item_id, phone, body, mode}`.
4. Extensão localiza a aba em `https://web.whatsapp.com/*`; se não houver, abre `…/send?phone=<E164>` (sem `text`).
5. Aguarda a conversa (timeout 15 s) e confere o cabeçalho contra o telefone.
6. Confere que o campo está vazio.
7. `clipboard.writeText(body)` no contexto do painel (gesto do usuário).
8. Na aba: foca o `contenteditable` e insere com `execCommand('insertText')`; fallback `ClipboardEvent('paste')`.
9. Retorna `inserted`. O foco fica no campo. **Nenhum Enter, nenhum clique em enviar.**
10. Humano revisa e envia.
11. `sent` por evidência `observed` (watcher read-only) ou `manual`.
12. Lock liberado; próximo item permitido.

## Códigos de bloqueio

`tab_missing`, `not_logged_in`, `chat_not_found`, `wrong_chat`, `composer_not_empty`, `insert_failed`, `timeout`, `theme_locked`, `already_inserted`.

## Guardas

- **Single-flight**: uma composição por vez.
- Campo não vazio → `blocked`, nunca sobrescreve.
- Cabeçalho divergente → `blocked: wrong_chat`.
- Aba múltipla → usa a gerenciada, ignora as demais.
- Foco indisponível → degrada para "somente clipboard" com aviso.
- Resposta do cliente → novo `queued`, nunca reabre o arquivado.

## Detecção de "enviada"

Conta bolhas de saída novas depois de `inserted_at` (não compara texto, que pode ser editado). Manual é a fonte da verdade; automático é conveniência que não bloqueia.

## Privacidade

- Corpo da mensagem nunca entra em log; só `item_id` + hash.
- Corpo nunca entra em URL.
- `clipboardWrite` apenas; proibido `clipboardRead`.
- Limpeza de clipboard é opcional e desligada por padrão.

## Aceite

1. Zero seletor de envio e zero `Enter` no módulo do WhatsApp.
2. Campo preenchido → `blocked`, texto intacto.
3. Cabeçalho errado → `blocked`.
4. Compose → `inserted`; manual → `sent`; contador do tema cai.
5. Resposta do cliente → novo `queued` no tema correto.
6. Logs sem corpo.
7. Permissões só de `web.whatsapp.com`, sem `cookies`.
