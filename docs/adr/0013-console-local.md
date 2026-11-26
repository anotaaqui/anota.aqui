# ADR 0013 — Console local servido pelo companion

**Status:** aceito

## Contexto

O console precisa ser visível e operável sem instalar nada além do navegador,
tanto durante o desenvolvimento quanto no primeiro uso do produto.

## Decisão

O console do operador é um **webapp local servido pelo companion** em
`127.0.0.1`, com views de Visão geral, Pedidos, Cozinha, Mensagens, Cardápio,
Pagamentos e Ajustes.

A leitura do WhatsApp Web é feita pelo companion via WebDriver BiDi (ADR 0014).
O console não envia mensagens: ele prepara e copia o texto; o humano cola e
pressiona Enter.

## Consequências

- O produto é utilizável hoje, com dados reais no SQLite, no navegador dedicado.
- Ações de operador (avançar pedido, confirmar pagamento, preparar mensagem)
  passam por HTTP local; o servidor escuta apenas em loopback.
- O mesmo desenho de views pode ser reaproveitado em qualquer cliente local.
