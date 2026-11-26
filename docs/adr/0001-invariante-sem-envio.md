# ADR 0001 — Invariante de não-envio

**Status:** aceito

## Contexto

Automatizar o envio no WhatsApp Web viola os Termos da Meta, expõe o número a banimento e transforma prompt injection em dano real ao cliente. O produto precisa de mensagens prontas, não de um bot que fala em nome da loja.

## Decisão

O sistema **não possui** a ação "enviar". A única capacidade de saída é `whatsapp.compose`, que copia e insere texto no campo de composição. Quem aperta Enter é o humano.

Consequências diretas:

- Nenhuma tool MCP chamada `send`/`submit`; nenhuma referência a botão de enviar no módulo do WhatsApp.
- `act.click`, `act.type`, `act.key` e `act.eval` são negados no domínio `web.whatsapp.com`.
- O agente enfileira (`outbox.enqueue`); o humano despacha.
- O item só vira `sent` por ação humana ou detecção observada (read-only).

## Aplicação

`tools/check-invariants.py` falha o build se aparecer `keydown Enter`, click em enviar, `submit`, `&text=` na URL ou leitura de clipboard no módulo do WhatsApp.

## Alternativas rejeitadas

- **API não oficial (Baileys/whatsapp-web.js)**: viola ToS e cria dependência de sessão frágil.
- **Cloud API no MVP**: exige app Meta, templates e exposição pública; incompatível com "na ponta" nesta fase.
- **Envio assistido com confirmação**: ainda é o sistema enviando; mantém o risco e a responsabilidade.
