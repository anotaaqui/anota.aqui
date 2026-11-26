# ADR 0011 — Python como runtime do companion

**Status:** aceito — substitui a ADR 0009 (Bun)

## Contexto

O maintainer é desenvolvedor sênior em Python e precisa supervisionar, revisar e propor melhorias no núcleo. O companion é majoritariamente I/O local: SQLite, máquina de estados, preço, fila de impressão, MCP e native messaging. O TypeScript foi escolhido para compartilhar tipos com a extensão, mas essa vantagem é fraca porque o contrato JSON é a fonte da verdade e o MCP é gerado a partir dele.

## Decisão

O **companion** (domínio, banco, MCP, native host, impressão, CLI) passa a ser **Python 3.11+**, empacotado com PyInstaller/Nuitka em binário único.

Permanecem como estão:

- **Extensão Firefox**: JavaScript (WebExtension).
- **Schema SQLite**: `core/schema/*.sql`, sem alteração.
- **Contratos MCP**: `contracts/mcp/*.json`, sem alteração.
- **Skills**: Markdown.
- **Instalador**: PowerShell, por integrar com Windows.

## Consequências

- Um runtime a menos: Bun sai do produto; Python entra (já presente na maioria das máquinas de desenvolvimento e instalável via winget no instalador).
- Binário menor (~15–25 MB), com falso positivo de antivírus como custo conhecido; mitigação por hash e, no futuro, Authenticode.
- Tipagem passa a ser responsabilidade de dataclasses/`Literal` + mypy opcional; o contrato JSON continua sendo o gate.
- Testes migram de `bun:test` para `pytest`, com os mesmos 48 casos como especificação de paridade.
- O instalador deixa de exigir Bun e passa a empacotar o executável Python.

## Migração

1. Congelar o TS na tag `v0.1.0-dev.4` como referência.
2. Portar os testes primeiro (paridade = especificação).
3. Portar o domínio puro (IDs, dinheiro, FSM).
4. Portar banco, repositórios, serviço de composição.
5. Portar MCP e native host, mantendo os smoke tests.
6. Rodar o core em Python contra um banco criado pelo TS para provar compatibilidade do schema.
7. Trocar binários e instalador; remover Bun; taguear `v0.2.0`.

O TS só é removido depois da paridade verde. Durante a migração ele vive em `core/` e o Python em `python/`.
