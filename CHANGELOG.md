# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Versionamento: [SemVer](https://semver.org/lang/pt-BR/).

## [Não publicado]

## [0.1.0-dev.1] - 2026-11-26

### Adicionado
- Fundação do repositório: convenções, arquitetura, roadmap e 8 ADRs.
- Modelo de dados SQLite em 32 tabelas STRICT, com 6 temas semeados e eventos append-only.
- Contratos das 8 tools MCP da caixa de saída e do WhatsApp — nenhuma com verbo de envio.
- Spike de impressão ESC/POS: preview de 48 colunas, CP850 com fallback, roteamento por setor, auto-teste e envio RAW via `winspool`.
- Spike de composição: `compose-core`/`compose-dom` com guardas, fixture auto-testável e validação no navegador (12/12).
- Extensão Firefox MV3 com permissões mínimas (`https://web.whatsapp.com/*` apenas).
- Gates: `tools/validate.py` (schema + contratos) e `tools/check-invariants.py` (sem envio, sem leitura de clipboard, manifesto mínimo).

