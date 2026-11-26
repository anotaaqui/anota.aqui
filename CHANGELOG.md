# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Versionamento: [SemVer](https://semver.org/lang/pt-BR/).

## [Não publicado]

## [0.1.0-dev.2] - 2026-11-26

### Adicionado
- Runtime **Bun 1.4.5** para o companion (ADR 0009), com `bun.lock` versionado.
- `core/src/db.ts`: abertura com WAL/foreign keys e migrações idempotentes.
- `core/src/ids.ts`: UUIDv7 ordenável por criação.
- `core/src/money.ts`: conversão BRL ↔ centavos e soma validada.
- `core/src/orders/fsm.ts`: máquina de estados do pedido com guardas (dinheiro exige humano, despacho exige pagamento confirmado).
- `core/src/orders/repo.ts`: criação com total calculado, transição com evento append-only e confirmação manual de pagamento atômica.
- `core/src/outbox/repo.ts`: cliente por telefone, enfileirar, inserir, bloquear, enviar, requeixar e cancelar, sempre com evento.
- `core/src/cli/anota.ts` e 30 testes de domínio.
- Binário único do companion (`bun build --compile`) com migrações embutidas e `SHA256SUMS` (ADR 0010).
- CI com testes, migrações embutidas, gates de schema/invariantes e spike de impressão.
- `LICENSE` (MIT), `SECURITY.md` e checklist de publicação em `docs/release.md`.

## [0.1.0-dev.1] - 2026-11-26

### Adicionado
- Fundação do repositório: convenções, arquitetura, roadmap e 8 ADRs.
- Modelo de dados SQLite em 32 tabelas STRICT, com 6 temas semeados e eventos append-only.
- Contratos das 8 tools MCP da caixa de saída e do WhatsApp — nenhuma com verbo de envio.
- Spike de impressão ESC/POS: preview de 48 colunas, CP850 com fallback, roteamento por setor, auto-teste e envio RAW via `winspool`.
- Spike de composição: `compose-core`/`compose-dom` com guardas, fixture auto-testável e validação no navegador (12/12).
- Extensão Firefox MV3 com permissões mínimas (`https://web.whatsapp.com/*` apenas).
- Gates: `tools/validate.py` (schema + contratos) e `tools/check-invariants.py` (sem envio, sem leitura de clipboard, manifesto mínimo).

