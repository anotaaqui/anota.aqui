# anota.aqui

Despachante de pedidos local-first para restaurantes: pedido â†’ pagamento confirmado â†’ cozinha â†’ status, com WhatsApp **assistido** (o sistema prepara, o humano envia).

Site: https://anotaaqui.github.io/
RepositÃ³rio: https://github.com/anotaaqui/anota.aqui

## O que este repositÃ³rio Ã©

Um produto que roda na ponta, sem nuvem no caminho crÃ­tico:

- **Console local (Python)** â€” pedidos, cozinha (KDS), mensagens, cardÃ¡pio importÃ¡vel do KiCardÃ¡pio, pagamentos, painel do Mercado Pago com gastos, atendimento assistido por LLM e temas.
- **Leitura do WhatsApp via BiDi** â€” o companion acompanha a conversa aberta no Firefox e classifica por regras com LLM opcional.
- **anota-core (companion local)** â€” SQLite, mÃ¡quina de estados do pedido, preÃ§o, fila ESC/POS, auditoria, servidor MCP.
- **OpenCode** â€” backend de agentes/skills/scripts, consumindo o MCP.

O plugin `@vymalo/opencode-browser` Ã© referÃªncia de arquitetura (broker, grupos, catÃ¡logo de tools), nÃ£o dependÃªncia. O fork remove screenshot, CDP, `eval` exposto e log de token, e adiciona allowlist por origem.

## Invariantes do produto

1. **Nenhum caminho de cÃ³digo envia mensagem no WhatsApp.** SÃ³ existe compor. Ver `docs/adr/0001-invariante-sem-envio.md`.
2. **Agente enfileira, humano despacha.** O modelo nunca recebe tools de envio, impressÃ£o, cancelamento ou estorno.
3. **PreÃ§o, disponibilidade e desconto sÃ£o calculados no core**, nunca pelo modelo.
4. **Escritor Ãºnico.** SÃ³ o companion escreve no SQLite.
5. **Sem screenshot.** A observaÃ§Ã£o Ã© o DOM estruturado, lido via WebDriver BiDi.
6. **Porta BiDi sÃ³ em loopback.** A leitura usa o Firefox com perfil dedicado em `127.0.0.1:9222`.

## Estrutura

```
docs/            arquitetura, specs, ADRs, roadmap
core/schema/     DDL SQLite (migraÃ§Ãµes numeradas)
contracts/       contratos das tools MCP
spikes/          provas de viabilidade (impressÃ£o RAW)
tools/           verificadores (invariantes)
skills/          skills persistidas do OpenCode
scripts/         scripts operacionais gerados/versionados
site/            site institucional estÃ¡tico (GitHub Pages)
```

## DocumentaÃ§Ã£o

- [Arquitetura](docs/architecture.md) Â· [Roadmap](docs/roadmap.md)
- [InstalaÃ§Ã£o](docs/install.md) Â· [Release](docs/release.md) Â· [RepositÃ³rio](docs/repository.md)
- [ADRs](docs/adr/) Â· [Como contribuir](CONTRIBUTING.md) Â· [SeguranÃ§a](SECURITY.md)

## Uso diÃ¡rio

Crie o atalho uma vez:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1
```

Cada clique em **anota.aqui** na Ãrea de Trabalho:

- sobe o console em `http://127.0.0.1:8790` (ou reutiliza o que jÃ¡ estÃ¡ no ar);
- abre o Firefox Developer Edition no perfil dedicado, com `--remote-debugging-port 9222`;
- carrega o webapp e o WhatsApp Web em abas.

Flags, logs e prÃ©-requisitos em [docs/start.md](docs/start.md).

## Rodar o console

```powershell
cd python
python -m anota_core.web.server --port 8790
```

Abra `http://127.0.0.1:8790`. Em **Ajustes**, clique em **Criar demonstraÃ§Ã£o** para popular pedidos, catÃ¡logo, transaÃ§Ãµes Pix e mensagens.

## Rodar os spikes

```powershell
# ImpressÃ£o ESC/POS â€” gera bytes + preview e valida largura de coluna
python spikes/print/escpos.py --demo --out out
python spikes/print/escpos.py --selftest

# Enviar RAW para uma impressora instalada (Windows)
powershell -File spikes/print/print-raw.ps1 -BytesPath out\comanda.bin -PrinterName "Nome da Impressora"

# Invariante "nunca envia"
python tools/check-invariants.py
```

## Versionamento

- **SemVer** com prÃ©-release durante o MVP: `0.2.0-dev.N`.
- **Conventional Commits** (`feat:`, `fix:`, `chore:`, `docs:`, `spike:`, `test:`).
- Uma tag por marco executÃ¡vel: `v0.2.0-dev.1`, `v0.2.0-dev.2`, â€¦
- `CHANGELOG.md` atualizado no mesmo commit da mudanÃ§a.
- O DDL Ã© versionado por arquivo numerado (`001_init.sql`); mudanÃ§as exigem nova migraÃ§Ã£o, nunca ediÃ§Ã£o retroativa.

## Estado

`v0.2.0-dev.20`: console do produto com pedidos, cozinha, mensagens lidas do WhatsApp Web via BiDi, triagem por regras e LLM, sugestÃ£o de resposta com preenchimento do campo, cardÃ¡pio, pagamentos, painel do Mercado Pago com gastos, temas e acompanhamento do cliente. O TS estÃ¡ congelado em `v0.1.0-dev.4`.

```powershell
cd python
python -m anota_core.web.server --port 8790
```
