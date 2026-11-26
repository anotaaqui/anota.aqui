# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Versionamento: [SemVer](https://semver.org/lang/pt-BR/).

## [Não publicado]

### Adicionado
- Fundação do repositório: convenções, ADRs, arquitetura e roadmap.
- DDL inicial do SQLite (catálogo, pedidos, cozinha, caixa de saída, impressão, auditoria).
- Contratos das tools MCP da caixa de saída e do WhatsApp.
- Spike de impressão ESC/POS: renderizador com preview de 48 colunas, auto-teste e envio RAW via spooler.
- Spike de composição: módulo `compose-core`/`compose-dom` e fixture auto-testável no navegador.
- Verificador de invariantes (`tools/check-invariants.py`): garante ausência de caminho de envio e de permissões excessivas.

## [0.1.0-dev.1] - 2026-11-26

### Adicionado
- Bootstrap: `README`, `VERSION`, `CHANGELOG`, `.gitignore`, `.gitattributes`.
