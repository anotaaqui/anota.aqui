# anota.aqui

Despachante de pedidos local-first para restaurantes: pedido → pagamento confirmado → cozinha → status, com WhatsApp **assistido** (o sistema prepara, o humano envia).

Site: https://anotaaqui.github.io/
Repositório: https://github.com/anotaaqui/anota.aqui

## O que este repositório é

Um produto que roda na ponta, sem nuvem no caminho crítico:

- **Console local (Python)** — pedidos, cozinha (KDS), mensagens, cardápio importável do KiCardápio, pagamentos, painel do Mercado Pago com gastos, atendimento assistido por LLM e temas.
- **Leitura do WhatsApp via BiDi** — o companion acompanha a conversa aberta no Firefox e classifica por regras com LLM opcional.
- **anota-core (companion local)** — SQLite, máquina de estados do pedido, preço, fila ESC/POS, auditoria, servidor MCP.
- **OpenCode** — backend de agentes/skills/scripts, consumindo o MCP.

O plugin `@vymalo/opencode-browser` é referência de arquitetura (broker, grupos, catálogo de tools), não dependência. O fork remove screenshot, CDP, `eval` exposto e log de token, e adiciona allowlist por origem.

## Invariantes do produto

1. **O console compõe; o envio é uma escolha do restaurante.** A resposta é preparada no tom da casa. O envio automático é opcional, usa a sua conta do WhatsApp e fica sob sua responsabilidade. Ver `docs/adr/0001-invariante-sem-envio.md`.
2. **Agente enfileira, humano despacha.** O modelo nunca recebe tools de envio, impressão, cancelamento ou estorno.
3. **Preço, disponibilidade e desconto são calculados no core**, nunca pelo modelo.
4. **Escritor único.** Só o companion escreve no SQLite.
5. **Sem screenshot.** A observação é o DOM estruturado, lido via WebDriver BiDi.
6. **Porta BiDi só em loopback.** A leitura usa o Firefox com perfil dedicado em `127.0.0.1:9222`.

## Estrutura

```
docs/            arquitetura, specs, ADRs, roadmap
core/schema/     DDL SQLite (migrações numeradas)
contracts/       contratos das tools MCP
spikes/          provas de viabilidade (impressão RAW)
tools/           verificadores (invariantes)
skills/          skills persistidas do OpenCode
scripts/         scripts operacionais gerados/versionados
site/            site institucional estático (GitHub Pages)
```

## Documentação

- [Arquitetura](docs/architecture.md) · [Roadmap](docs/roadmap.md)
- [Instalação](docs/install.md) · [Release](docs/release.md) · [Repositório](docs/repository.md)
- [ADRs](docs/adr/) · [Como contribuir](CONTRIBUTING.md) · [Segurança](SECURITY.md)

## Colaboração

O repositório é público e contribuições entram por **PR**, com CI verde. As
tarefas abertas para a comunidade e agentes estão em
[`community/THREADS.md`](community/THREADS.md); o contrato para agentes está em
[`community/AGENTES.md`](community/AGENTES.md).

- Threads/issues: <https://github.com/anotaaqui/anotaaqui.github.io/issues>
- PRs: <https://github.com/anotaaqui/anota.aqui/pulls>
- Aprovação final é humana; nada é mesclado automaticamente.
- `main` protegida: PR + checks + 1 aprovação do code owner. Colaborador
  contribui por fork + PR; só o mantenedor faz merge.

## Uso diário

Crie o atalho uma vez:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1
```

Cada clique em **anota.aqui** na Área de Trabalho:

- sobe o console em `http://127.0.0.1:8790` (ou reutiliza o que já está no ar);
- abre o Firefox Developer Edition no perfil dedicado, com `--remote-debugging-port 9222`;
- carrega o webapp e o WhatsApp Web em abas.

Flags, logs e pré-requisitos em [docs/start.md](docs/start.md).

## Instalação (código público)

Não há mais instalador/setup.exe; a instalação é pelo repositório.
Requisitos: Windows 10/11, Python 3.11+, Firefox (BiDi) e Git (ou o ZIP).

```powershell
git clone https://github.com/anotaaqui/anota.aqui C:\anota.aqui
cd C:\anota.aqui
python -m pip install -r python\requirements.txt
powershell -ExecutionPolicy Bypass -File scripts\start-all.ps1
```

O script sobe o console em `http://127.0.0.1:8790`, cria o perfil dedicado do
Firefox e abre o WhatsApp Web. Para encerrar:
`powershell -ExecutionPolicy Bypass -File scripts\stop-anota.ps1`.

Sem Git, baixe o ZIP:
`https://github.com/anotaaqui/anota.aqui/archive/refs/heads/main.zip`.
Detalhes em [docs/install.md](docs/install.md).

## Rodar o console

```powershell
cd python
python -m anota_core.web.server --port 8790
```

Abra `http://127.0.0.1:8790`. Em **Ajustes**, clique em **Criar demonstração** para popular pedidos, catálogo, transações Pix e mensagens.

## Rodar os spikes

```powershell
# Impressão ESC/POS — gera bytes + preview e valida largura de coluna
python spikes/print/escpos.py --demo --out out
python spikes/print/escpos.py --selftest

# Enviar RAW para uma impressora instalada (Windows)
powershell -File spikes/print/print-raw.ps1 -BytesPath out\comanda.bin -PrinterName "Nome da Impressora"

# Invariante "nunca envia"
python tools/check-invariants.py
```

## Versionamento

- **SemVer** com pré-release durante o MVP: `0.2.0-dev.N`.
- **Conventional Commits** (`feat:`, `fix:`, `chore:`, `docs:`, `spike:`, `test:`).
- Uma tag por marco executável: `v0.2.0-dev.1`, `v0.2.0-dev.2`, …
- `CHANGELOG.md` atualizado no mesmo commit da mudança.
- O DDL é versionado por arquivo numerado (`001_init.sql`); mudanças exigem nova migração, nunca edição retroativa.

## Estado

`v0.2.0-dev.71`: console do produto com pedidos, cozinha, mensagens lidas do WhatsApp Web via BiDi, triagem por regras e LLM, sugestão de resposta com preenchimento do campo, cardápio, pagamentos, painel do Mercado Pago com gastos, temas e acompanhamento do cliente. Execução local pelo código público (Python + Firefox/BiDi), sem instalador. Atalho **Parar anota.aqui** e a jornada em vídeo na landing. O TS está congelado em `v0.1.0-dev.4`.

```powershell
cd python
python -m anota_core.web.server --port 8790
```
