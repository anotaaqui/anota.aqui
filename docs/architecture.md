# Arquitetura

## Componentes

```
WhatsApp Web (atendente humano)
   ▲  revisa, cola e envia
   │
┌──┴──────────────────────────────────────────────┐
│ Firefox Developer Edition — perfil dedicado     │
│ web.whatsapp.com                                │
│ BiDi ws://127.0.0.1:9222/session (somente leitura)│
└──▲──────────────────────────────────────────────┘
   │ DOM da conversa aberta
┌──┴──────────────────────────────────────────────┐
│ anota-core (companion Python)                   │
│ SQLite WAL · FSM · preço · outbox · ESC/POS     │
│ MCP stdio · console em 127.0.0.1:8790           │
└──▲──────────────────────────────────────────────┘
   │ MCP (stdio)
┌──┴──────────────────────────────────────────────┐
│ OpenCode (skills, scripts, LLM opcional)        │
└─────────────────────────────────────────────────┘
   │ WritePrinter RAW
   ▼
Impressora térmica (USB, driver do fabricante)
```

## Fronteiras

| Componente | Pode | Não pode |
|---|---|---|
| Firefox + BiDi | ler o DOM da conversa aberta, receber foco e texto colado pelo humano | clicar em enviar, digitar, ler cookies, chamar a API do WhatsApp |
| anota-core | escrever SQLite, calcular preço, enfileirar impressão, ler via BiDi, servir o console | acessar o DOM de outras abas, enviar mensagem, confirmar pagamento sozinho |
| OpenCode | propor drafts, enfileirar itens, rodar skills/scripts aprovados | compor, enviar, imprimir, confirmar pagamento, cancelar pedido |
| Humano | despachar, colar, enviar, confirmar pagamento, aprovar exceções | — |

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

`inserted` significa **copiado e pronto no console**; nada é digitado na página.
O humano cola no WhatsApp Web e aperta Enter. O lock de composição é global
porque o WhatsApp Web tem um único painel de conversa.

## Leitura do WhatsApp

O companion abre uma sessão BiDi com o Firefox, localiza a aba
`web.whatsapp.com` e avalia um extrator a cada 3 s. Cada mensagem renderizada tem
`data-pre-plain-text` (`[HH:MM, DD/MM/AAAA] Autor: `) e `data-id`. O telefone do
contato vem do modelo da conversa, não do cabeçalho. Nada é clicado, digitado ou
enviado.

## Decisões adiadas

- **WebDriver BiDi para portais de terceiros** (ex.: iFood): mesma instância
  gerenciada, sem anexar à sessão diária do usuário.
- **Stripe**: polling de PaymentIntent pelo core, sem webhook público.
- **Cloud API oficial** para status: fase 2.

## Fatos de plataforma que sustentam o desenho

- Firefox ≥ 141 não tem CDP; apenas BiDi.
- BiDi exige `--remote-debugging-port` e não tem autenticação; escuta só em
  loopback.
- WhatsApp On-Premises API encerrada em 23/10/2025.
