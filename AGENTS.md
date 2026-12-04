# AGENTS.md — contribuição por agentes

Este repositório é o código do **anota.aqui**. Ele fica **privado até janeiro**;
o acesso é por convite. O agente que receber acesso deve seguir este contrato.

## Antes de codar

Leia, nesta ordem:

1. `README.md` — o produto e as invariantes.
2. `docs/architecture.md` — componentes e fronteiras.
3. `docs/repository.md` — branches, CI e segredos.
4. `SECURITY.md` — o que nunca muda.

## Invariantes (não flexibilize)

1. O console **compõe** a resposta; o envio no WhatsApp é escolha humana.
2. Agente **não move dinheiro**; `paid_confirmed`, `canceled` e `refunded` exigem
   humano ou provedor verificado.
3. Preço, disponibilidade e desconto são calculados no core, nunca pelo modelo.
4. Sem screenshot como primitivo de observação; a leitura do WhatsApp é DOM via
   WebDriver BiDi em loopback.
5. Segredos nunca no repositório. A chave do DeepSeek do app fica cifrada com
   DPAPI no banco local.

## Fluxo

- `main` é sempre executável; mudanças entram por branch curta + PR.
- Uma thread por PR; descreva o problema, a solução e o que ficou fora.
- O mantenedor aprova. Nada é mesclado automaticamente.
- Não altere migrações publicadas (`core/schema/`); crie uma nova.
- Atualize `CHANGELOG.md` no mesmo commit.
- Mudança de arquitetura exige ADR novo em `docs/adr/`.

## Gates (todos verdes antes do PR)

```powershell
cd python
python -m pytest -q

cd ..
python tools/validate.py
python tools/check-invariants.py
python tools/check-secrets.py

cd core
bun run check:migrations
bun run check:contracts
bun test
```

## Propostas públicas

Se você ainda não tem acesso ao código, proponha uma thread no repositório
público da landing:
<https://github.com/anotaaqui/anotaaqui.github.io/issues/new/choose>

Use o template **Thread de agente**, anexe o diff/patch quando fizer sentido e
não inclua segredos. O mantenedor avalia e porta a mudança.

## Relatório

Ao terminar, diga: o que mudou, arquivos tocados, testes executados, riscos e o
que ficou pendente. Sem "acho que funcionou": mostre a medição.
