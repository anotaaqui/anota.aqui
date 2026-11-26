# RepositÃ³rio

- **URL:** https://github.com/anotaaqui/anota.aqui
- **Visibilidade:** privado por enquanto
- **Branch principal:** `main`
- **LicenÃ§a:** MIT (`LICENSE`)

## Mapa

| Caminho | ConteÃºdo |
|---|---|
| `python/anota_core/` | Companion: domÃ­nio, SQLite, MCP, pagamentos, webapp |
| `core/` | ImplementaÃ§Ã£o TypeScript legada, congelada em `v0.1.0-dev.4` |
| `core/schema/` | MigraÃ§Ãµes SQLite numeradas |
| `contracts/mcp/` | Contratos das tools MCP com `exposedToAgent` |
| `docs/` | Arquitetura, specs, ADRs, instalaÃ§Ã£o, release |
| `skills/` | Skills persistidas do OpenCode |
| `spikes/` | ImpressÃ£o ESC/POS |
| `tools/` | Validadores de schema, contratos e invariantes |

## Fluxo de branches

- `main` Ã© sempre executÃ¡vel.
- MudanÃ§as entram por branch curta + PR, mesmo em repositÃ³rio privado.
- Recomendado proteger `main`: PR obrigatÃ³rio, CI verde, sem force push, histÃ³rico linear.

## CI

`.github/workflows/ci.yml` roda em push e PR:

- `core`: `bun install`, `check:migrations`, `check:contracts`, `bun test`, CLI em SQLite temporÃ¡rio.
- `gates`: `tools/validate.py` e `tools/check-invariants.py`.
- `spikes`: `escpos.py --selftest`.

## Releases

- SemVer com prÃ©-release: `v0.2.0-dev.N`.
- Tag anotada por marco executÃ¡vel.
- `VERSION` e `python/anota_core/version.py` andam juntos.
- BinÃ¡rios e `SHA256SUMS` sÃ£o anexados em Releases (`docs/release.md`).

## Segredos

Nunca versionar:

- Access Token do Mercado Pago (fica cifrado com DPAPI no banco local)
- credenciais do GitHub, DeepSeek ou qualquer provedor
- `data/`, `*.sqlite`, `auth.json`, `dist/`

O MCP do Mercado Pago Ã© autenticado por OAuth no OpenCode; as credenciais ficam fora do repositÃ³rio. O painel do anota.aqui usa o token do campo Pagamentos, cifrado localmente.

Se um token aparecer em commit, issue, print ou chat: rotacione no provedor, remova o valor e, se necessÃ¡rio, reescreva o histÃ³rico antes de tornar o repositÃ³rio pÃºblico.

## Clonar

```powershell
git clone https://github.com/anotaaqui/anota.aqui.git
cd anota.aqui
```

O repositÃ³rio Ã© privado; o clone exige autenticaÃ§Ã£o do GitHub.
