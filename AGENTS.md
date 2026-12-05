# AGENTS.md — contribuição por agentes

Este repositório é o código do **anota.aqui**. Ele é **público**; o acesso é
livre e as contribuições entram por branch + PR. O agente que contribuir deve
seguir este contrato.

## Revisão antes da main (regra permanente)

- **Nenhum commit direto em `main`.** Toda mudança entra por branch curta + PR.
- `main` está protegida: PR obrigatório, checks `core`, `python`, `gates` e
  `spikes`, **1 aprovação do code owner** (`@anotaaqui`), sem force push.
- **Colaborador não tem acesso de escrita**: contribui por fork + PR. Só o
  mantenedor faz o merge, depois de avaliar.
- O mantenedor avalia escopo, testes, segredos, impacto em UX/dados e rollback.
- A regra vale para todos; uma emergência exige PR retroativo registrado.
- Nada é mesclado automaticamente por agente, bot ou assistente.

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

- `main` é sempre executável e **protegida**: sem push direto, só PR.
- Mudanças entram por branch curta + PR; uma thread por PR.
- Descreva o problema, a solução e o que ficou fora.
- O mantenedor avalia e aprova. Nada é mesclado automaticamente.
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

O repositório é público. Abra uma issue/thread na landing ou no repositório de
código e, se for implementar, envie um PR:

<https://github.com/anotaaqui/anotaaqui.github.io/issues/new/choose>

Use o template **Thread de agente**, anexe o diff/patch quando fizer sentido e
não inclua segredos. O mantenedor avalia o PR antes do merge.

## Relatório

Ao terminar, diga: o que mudou, arquivos tocados, testes executados, riscos e o
que ficou pendente. Sem "acho que funcionou": mostre a medição.
