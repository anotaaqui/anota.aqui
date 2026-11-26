# ADR 0008 — Nome do produto: anota.aqui

**Status:** aceito

## Decisão

O produto e a extensão se chamam **anota.aqui**.

- Nome de exibição: `anota.aqui` (minúsculas, com ponto).
- ID da extensão Firefox: `anota-aqui@local` (provisório até a publicação).
- Namespace interno: `anota` (pacotes, MCP `anota-core`).

## Risco registrado: colidência de marca

`anota.aqui` é visual e foneticamente próximo de **Anota AI**, concorrente direto no mesmo segmento (automação de pedidos para restaurantes) e com marca em uso no Brasil. Isso cria risco de confusão de marca e de contestação.

Mitigações obrigatórias antes de qualquer distribuição pública:

1. Busca de anterioridade no INPI (classes 9, 35, 42) e verificação de domínio.
2. Identidade visual e verbal própria: não usar logo, cores, mascote, bordões ou textos da Anota AI.
3. Nunca citar "Anota AI" em copy, screenshots, site ou material de venda.
4. Revisão jurídica do nome antes do lançamento; o nome pode ser trocado sem impacto técnico (apenas `manifest.name`, ID e textos).

O nome é uma decisão de produto, não uma dependência técnica: nada no código depende dele além de strings de exibição.

## Consequências

- `README`, `manifest.json`, console e contratos usam `anota.aqui`.
- O MCP continua `anota-core` (nome interno estável).
- Qualquer troca futura de nome é um commit de strings + bump de versão da extensão.
