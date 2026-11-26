# ADR 0013 — Console local servido pelo companion

**Status:** aceito — complementa a ADR 0002

## Contexto

A ADR 0002 definiu a aba da extensão como console do operador. Isso exige Firefox Developer Edition, perfil dedicado e uma extensão carregada — barreira alta para visualizar e operar o produto durante o desenvolvimento e para o primeiro uso.

## Decisão

O console do operador é um **webapp local servido pelo companion** em `127.0.0.1`, com views de Visão geral, Pedidos, Cozinha, Mensagens, Cardápio, Pagamentos e Ajustes.

A extensão continua sendo a **ponte** para o WhatsApp Web (compor sem enviar). O HTML do console pode ser embutido na extensão mais tarde, sem reescrever a lógica.

## Consequências

- O produto é utilizável hoje, sem instalar extensão, com dados reais no SQLite.
- Ações de operador (avançar pedido, confirmar pagamento, preparar mensagem) passam por HTTP local; em produção isso exige autenticação local ou native messaging. No MVP, o servidor escuta apenas em loopback.
- O console não substitui a extensão: sem ela, a mensagem é copiada, mas não inserida no campo do WhatsApp.
- O mesmo desenho de views pode ser reaproveitado na aba da extensão.
