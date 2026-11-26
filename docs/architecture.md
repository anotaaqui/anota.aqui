# Arquitetura

## Componentes

```
WhatsApp (atendente humano)
   │  cola texto / menu de contexto
   ▼
┌────────────── OpenCode (backend de agentes) ──────────────┐
│ skills persistidas · scripts versionados · permissões     │
│ cliente MCP: anota-core                                   │
└───────────▲───────────────────────────────▲───────────────┘
            │ MCP (stdio)                   │ MCP
┌───────────┴──────────────┐     ┌──────────┴─────────────┐
│ anota-core (companion)   │     │ browser-bridge         │
│ SQLite WAL · FSM · preço │     │ fork sem screenshot    │
│ fila ESC/POS · auditoria │     │ observe.* / compose    │
└───────────┬──────────────┘     └──────────▲─────────────┘
            │ WritePrinter RAW              │ Native Messaging
            ▼                               │
     Impressora térmica          ┌──────────┴─────────────┐
     (USB, driver do fabricante) │ Extensão Firefox MV3   │
                                 │ console + ponte        │
                                 └────────────────────────┘
```

## Fronteiras

| Componente | Pode | Não pode |
|---|---|---|
| Extensão | abrir/focar aba, compor no campo, ler estado de conversa (read-only), hospedar o console | enviar mensagem, ler cookies, `eval` genérico, falar com host fora da allowlist |
| anota-core | escrever SQLite, calcular preço, enfileirar impressão, emitir eventos | acessar o DOM do navegador, chamar a API do WhatsApp |
| OpenCode | propor drafts, enfileirar itens, rodar skills/scripts aprovados | compor, enviar, imprimir, confirmar pagamento, cancelar pedido |
| Humano | despachar, enviar, confirmar pagamento, aprovar exceções | — |

## Fluxo do pedido

```
draft → quoted → awaiting_payment → paid_confirmed → dispatched
      → in_production → ready → out_for_delivery → delivered
                     ↘ canceled | refunded (somente humano)
```

Cada transição grava `order_events` (append-only) com `actor` e `run_id`.

## Fluxo da caixa de saída

```
queued → inserting → inserted → sent → archived
   ↘ blocked | canceled | expired
```

O lock de composição é global (o WhatsApp Web tem um único painel de conversa).

## Decisões adiadas

- **WebDriver BiDi**: só para portais de terceiros (ex.: iFood) que exijam rede/corpo de resposta. Requer instância gerenciada com `--remote-debugging-port`; não anexa à sessão diária do usuário.
- **Stripe**: polling de PaymentIntent pelo core, sem webhook público.
- **Cloud API oficial** para status: fase 2.

## Fatos de plataforma que sustentam o desenho

- Firefox ≥ 141 não tem CDP; apenas BiDi.
- Firefox MV3 usa *event page*, não service worker.
- Firefox 128+ suporta `world: "MAIN"` (imune a CSP da página).
- Firefox 151+ suporta Web Serial; **não** suporta WebUSB.
- WhatsApp On-Premises API encerrada em 23/10/2025.
