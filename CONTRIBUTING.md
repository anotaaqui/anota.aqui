# Como contribuir

> **Repositório público.** Contribuições entram por **branch + PR**, com CI
> verde. **Nenhum commit direto em `main`**; o mantenedor avalia cada PR antes
> do merge. Threads e propostas:
> <https://github.com/anotaaqui/anotaaqui.github.io/issues/new/choose>.

## Revisão antes da main

- Toda mudança nasce em branch curta e vira PR para `main`.
- `main` está protegida: checks `core`, `python`, `gates` e `spikes`, 1
  aprovação do code owner, sem force push.
- **Colaborador não tem escrita**: contribui por fork + PR. Só o mantenedor faz
  o merge, depois de avaliar.
- O mantenedor revisa escopo, testes, segredos, impacto em UX/dados e rollback.
- Vale inclusive para o mantenedor; emergência exige PR retroativo registrado.
- Nada é mesclado automaticamente por agente, bot ou assistente.

## Escopo

O anota.aqui é um console local de operação para restaurantes: pedidos, cozinha, mensagens assistidas, cardápio, pagamentos e acompanhamento do cliente. O produto roda na ponta; não há nuvem no caminho crítico.

Antes de abrir um PR, leia:

- `docs/architecture.md` — componentes e fronteiras
- `docs/adr/` — decisões e o porquê
- `SECURITY.md` — invariantes de segurança
- `docs/roadmap.md` — o que está dentro e fora do MVP

## Ambiente

- **Python 3.11+** (testado em 3.13) para o companion, MCP e console
- **PowerShell 5.1+** no Windows para scripts de instalação
- **Bun 1.4.5** apenas para o core TypeScript legado (`core/`), congelado em `v0.1.0-dev.4`

## Rodar

```powershell
cd python
python -m anota_core.web.server --port 8790
```

O console abre em `http://127.0.0.1:8790`. Use **Criar demonstração** em Ajustes para popular pedidos, catálogo, transações Pix e mensagens.

## Testes e gates

```powershell
# domínio, pagamentos, MCP, alertas, notificações
cd python
python -m pytest -q

# schema, contratos e invariantes
cd ..
python tools/validate.py
python tools/check-invariants.py
python tools/check-secrets.py

# legado TypeScript
cd core
bun run check:migrations
bun run check:contracts
bun test
```

Um PR só é aceito com todos os gates verdes.

## Estrutura

```
python/anota_core/   companion: domínio, banco, MCP, pagamentos, webapp
core/                implementação TypeScript legada (referência)
core/schema/         migrações SQLite numeradas
contracts/           contratos das tools MCP
docs/                arquitetura, specs, ADRs, instalação, release
skills/              skills do OpenCode
spikes/              provas de viabilidade (impressão)
tools/               verificadores
```

## Invariantes que não se negociam

1. **Nenhum caminho envia mensagem no WhatsApp.** Só existe compor.
2. **Agente nunca move dinheiro.** `paid_confirmed`, `canceled` e `refunded` exigem humano ou provedor verificado.
3. **Preço é calculado no core**, nunca pelo modelo.
4. **Sem screenshot** como primitivo de observação; a leitura do WhatsApp é DOM via BiDi.
5. **Nenhum processo fala com o navegador fora de loopback.**
6. **Segredos nunca no repositório.** Tokens do Mercado Pago ficam cifrados com DPAPI no banco local.

`python tools/check-invariants.py` falha o build se algum desses pontos for violado.

## Commits

- **Conventional Commits**: `feat:`, `fix:`, `docs:`, `chore:`, `test:`, `spike:`, `refactor:`.
- Um commit por mudança lógica; mensagens no imperativo e com contexto.
- Atualize `CHANGELOG.md` no mesmo commit.
- Mudança de arquitetura exige ADR novo em `docs/adr/` (nunca edite um ADR aceito; crie outro que o substitua).
- Migração de banco é sempre um arquivo novo em `core/schema/`; nunca edite uma migração publicada.

## Pull requests

- Descreva o problema, a solução e o que ficou fora.
- Liste os testes executados.
- Inclua migração + contrato + teste quando mudar o domínio.
- Para UI, anexe uma captura de tela do estados vazio e populado (captura de PR é permitida; o produto não usa screenshot como ferramenta de agente).
- Nunca inclua `.env`, `auth.json`, `data/`, `dist/` ou tokens.

## Segurança

Encontrou uma vulnerabilidade? Siga `SECURITY.md`. Não abra issue pública com detalhe explorável.

Se um token vazar (chat, log, print), rotacione imediatamente no provedor e remova o valor de qualquer arquivo. O histórico do git não deve conter segredos; se contiver, reescreva antes de publicar.
