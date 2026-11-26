# ADR 0009 — Bun como runtime do companion

**Status:** substituído pela ADR 0011 (Python)

## Contexto

O produto tem duas linguagens possíveis no core: TypeScript (alinhado com a extensão) ou Python (já disponível na máquina). A ponte extensão ↔ core vive de contratos JSON; divergência de tipos entre os dois lados é a principal fonte de bug nesse tipo de integração.

## Decisão

**Bun 1.4.5** roda o `anota-core`.

- TypeScript nativo, sem passo de build.
- `bun:sqlite` com WAL, síncrono e sem dependência nativa.
- `bun test` como runner.
- Possibilidade de binário único no futuro.
- Mesma linguagem da extensão: um único conjunto de tipos de contrato.

Instalação: `winget install Oven-sh.Bun` (pacote `Oven-sh.Bun`), PATH de usuário. O `bun.lock` é versionado.

## Alternativas rejeitadas

- **Node + TS**: exige toolchain (tsc/tsx/esbuild) e mais um passo de build para o mesmo resultado.
- **Python**: zero instalação, mas cria dois idiomas no projeto e duplica os tipos do contrato; o custo aparece justamente na ponte.

## Consequências

- O core depende de APIs do Bun (`bun:sqlite`); trocar de runtime depois exige uma camada de banco.
- A extensão continua sendo JavaScript puro de navegador, sem bundler no MVP.
- O CI precisa de Bun para rodar `bun test`.
