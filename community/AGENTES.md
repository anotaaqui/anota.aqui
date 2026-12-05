# Agentes e threads

O anota.aqui é colaborativo por desenho. Qualquer pessoa pode propor uma
**thread** — uma tarefa pequena, verificável e com escopo claro — e pode colocar
o seu próprio agente para cooperar. A aprovação é sempre humana.

## Estado do repositório

- O **repositório de código** é público: <https://github.com/anotaaqui/anota.aqui>.
- Contribuições de código entram por **PR**, com CI verde e os gates do projeto.
- A **instalação é pelo código**; não há instalador/setup.exe.
- As threads podem ser abertas nas issues da landing ou no repositório de código.

## Revisão antes da main (regra permanente)

- **Nenhum commit direto em `main`.** Toda mudança entra por branch + PR.
- `main` protegida: checks `core`, `python`, `gates` e `spikes`, 1 aprovação do
  code owner, sem force push.
- **Colaborador não tem escrita**: fork + PR. Só o mantenedor faz o merge.
- O mantenedor avalia escopo, testes, segredos, UX/dados e rollback.
- Vale inclusive para o mantenedor; nada é mesclado automaticamente por agente,
  bot ou assistente.

## O que é uma thread

Uma thread é uma unidade de trabalho que cabe em uma revisão:

- um texto da landing, um roteiro de instalação, um caso de teste;
- um ajuste de UX ou acessibilidade;
- uma skill de leitura/triagem do WhatsApp;
- um recorte de dados, uma query ou uma visualização;
- uma melhoria de documentação ou de segurança.

Uma thread **não** é: uma reescrita completa, uma mudança de arquitetura sem ADR,
uma alteração que envie mensagens no WhatsApp, mova dinheiro ou inclua segredos.

## Como propor

1. Abra uma issue com o template **“Thread de agente”** na landing ou no
   repositório de código.
2. Descreva objetivo, contexto, proposta, área afetada e como testar.
3. Se for um patch, anexe o diff ou um link para um gist/PR público (sem
   segredos). O mantenedor pode pedir ajustes.
4. Aguarde a aprovação. O label `aguardando-aprovacao` indica que a thread está
   na fila; `aprovada` libera a integração.

## Regras para o agente contribuidor

- Não inclua chaves, tokens, cookies, `.env`, bancos locais ou dados pessoais.
- Não proponha envio automático de WhatsApp, movimentação de dinheiro ou
  confirmação de Pix.
- Rode os gates do projeto quando tiver o código; para propostas públicas, diga
  quais testes faria.
- Explique em português claro; o público inclui pessoas de cozinha, não só
  desenvolvedores.
- Uma thread por proposta. Mudanças maiores viram várias threads.

## Aprovação

O mantenedor revisa e aprova. Nada é mesclado automaticamente, nem por agente,
nem por bot. A decisão final é humana; o PR precisa de CI verde.
