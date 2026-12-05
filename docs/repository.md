# Repositório

- **URL:** https://github.com/anotaaqui/anota.aqui
- **Landing page:** https://github.com/anotaaqui/anotaaqui.github.io
- **Site publicado:** https://anotaaqui.github.io/
- **Visibilidade:** público
- **Comunidade pública:** https://github.com/anotaaqui/anotaaqui.github.io/issues/new/choose
- **Roteiro de instalação:** https://raw.githubusercontent.com/anotaaqui/anotaaqui.github.io/main/INSTALL_AGENT.md
- **Branch principal:** `main`
- **Licença:** MIT (`LICENSE`)

## Mapa

| Caminho | Conteúdo |
|---|---|
| `python/anota_core/` | Companion: domínio, SQLite, MCP, pagamentos, webapp |
| `core/` | Implementação TypeScript legada, congelada em `v0.1.0-dev.4` |
| `core/schema/` | Migrações SQLite numeradas |
| `contracts/mcp/` | Contratos das tools MCP com `exposedToAgent` |
| `docs/` | Arquitetura, specs, ADRs, instalação, release |
| `skills/` | Skills persistidas do OpenCode |
| `spikes/` | Impressão ESC/POS |
| `tools/` | Validadores de schema, contratos e invariantes |

## Fluxo de branches

- `main` é sempre executável e **protegida**: sem push direto, sem force push.
- Toda mudança entra por branch curta + PR, com CI verde e avaliação humana.
- O PR precisa dos checks `core`, `python`, `gates` e `spikes` e de **1
  aprovação do code owner** (`@anotaaqui`).
- **Colaborador não tem escrita**: contribui por fork + PR. Só o mantenedor faz
  o merge, depois de avaliar.
- Uma thread por PR; descreva o problema, a solução e o rollback.

## Colaboração

- O repositório de código é **público**; a instalação é pelo código, sem
  instalador.
- Contribuições de código entram por **PR** para `main`, com CI verde e os gates
  abaixo. O mantenedor revisa e aprova; nada é mesclado automaticamente.
- As threads da comunidade ficam nas issues da landing e do repositório de
  código:
  <https://github.com/anotaaqui/anotaaqui.github.io/issues>.
- O contrato para agentes convidados está em `AGENTS.md`.

## CI

`.github/workflows/ci.yml` roda em push e PR:

- `core`: `bun install`, `check:migrations`, `check:contracts`, `bun test`, CLI em SQLite temporário.
- `gates`: `tools/validate.py` e `tools/check-invariants.py`.
- `spikes`: `escpos.py --selftest`.

## Releases

- SemVer com pré-release: `v0.2.0-dev.N`.
- Tag anotada por marco executável.
- `VERSION` e `python/anota_core/version.py` andam juntos.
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
git clone https://github.com/anotaaqui/anota.aqui.git
cd anota.aqui
```

O clone é público e não exige autenticação. A instalação é pelo código; não há
instalador/setup.exe.
