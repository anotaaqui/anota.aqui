# Repositório

- **URL:** https://github.com/zionfm/anota-aqui
- **Visibilidade:** privado por enquanto
- **Branch principal:** `main`
- **Licença:** MIT (`LICENSE`)

## Mapa

| Caminho | Conteúdo |
|---|---|
| `python/anota_core/` | Companion: domínio, SQLite, MCP, pagamentos, webapp |
| `core/` | Implementação TypeScript legada, congelada em `v0.1.0-dev.4` |
| `core/schema/` | Migrações SQLite numeradas (`001` a `005`) |
| `contracts/mcp/` | Contratos das tools MCP com `exposedToAgent` |
| `extension/` | Add-on Firefox MV3: ponte e console |
| `docs/` | Arquitetura, specs, ADRs, instalação, release |
| `skills/` | Skills persistidas do OpenCode |
| `spikes/` | Impressão ESC/POS e composição no navegador |
| `tools/` | Validadores de schema, contratos e invariantes |

## Fluxo de branches

- `main` é sempre executável.
- Mudanças entram por branch curta + PR, mesmo em repositório privado.
- Recomendado proteger `main`: PR obrigatório, CI verde, sem force push, histórico linear.

## CI

`.github/workflows/ci.yml` roda em push e PR:

- `core`: `bun install`, `check:migrations`, `check:contracts`, `bun test`, CLI em SQLite temporário.
- `gates`: `tools/validate.py` e `tools/check-invariants.py`.
- `spikes`: `escpos.py --selftest`.

## Releases

- SemVer com pré-release: `v0.2.0-dev.N`.
- Tag anotada por marco executável.
- `VERSION` e `python/anota_core/version.py` andam juntos; a extensão tem versão própria em `extension/manifest.json`.
- Binários e `SHA256SUMS` são anexados em Releases (`docs/release.md`).

## Segredos

Nunca versionar:

- Access Token do Mercado Pago (fica cifrado com DPAPI no banco local)
- credenciais do GitHub, DeepSeek ou qualquer provedor
- `data/`, `*.sqlite`, `auth.json`, `dist/`

O MCP do Mercado Pago é autenticado por OAuth no OpenCode; as credenciais ficam fora do repositório. O painel do anota.aqui usa o token do campo Pagamentos, cifrado localmente.

Se um token aparecer em commit, issue, print ou chat: rotacione no provedor, remova o valor e, se necessário, reescreva o histórico antes de tornar o repositório público.

## Clonar

```powershell
git clone https://github.com/zionfm/anota-aqui.git
cd anota-aqui
```

O repositório é privado; o clone exige autenticação do GitHub.
