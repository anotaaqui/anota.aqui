# ADR 0014 — Leitura do WhatsApp via WebDriver BiDi

## Status

Aceito.

## Contexto

A primeira versão lia o WhatsApp Web por um script injetado no navegador. O DOM
mudou e as classes `.message-in`, `.message-out` e `.selectable-text` deixaram de
existir. Manter código injetado também exigia empacotamento próprio e uma ponte
entre navegador e console.

O Firefox Developer Edition expõe WebDriver BiDi em
`ws://127.0.0.1:9222/session` quando iniciado com
`--remote-debugging-port 9222`.

## Decisão

A leitura passa a ser feita pelo companion em Python, sem código injetado na
página:

1. O atalho abre o Firefox Developer Edition com o perfil dedicado e a porta
   9222.
2. O companion abre uma sessão BiDi e localiza a aba `web.whatsapp.com`.
3. A cada 3 s avalia um extrator no contexto da aba. Cada mensagem renderizada
   tem `data-pre-plain-text` no formato `[HH:MM, DD/MM/AAAA] Autor: `, que dá a
   data completa, e `data-id`, que é a chave de deduplicação.
4. O resultado entra em `whatsapp_messages`; as regras classificam na hora e o
   worker de LLM refina depois, se estiver ligado.

O extrator não clica, não digita e não envia. Ele só lê o DOM.

## Consequências

- A instalação fica restrita ao companion, ao navegador e ao perfil dedicado.
- A leitura funciona com a aba em segundo plano.
- O Remote Agent não tem autenticação: escuta só em `127.0.0.1` e nunca deve ser
  exposto na rede.
- Apenas a conversa aberta e as mensagens renderizadas são lidas; mídia e áudio
  ficam de fora.
