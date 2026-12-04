# Agentes e threads

O anota.aqui é colaborativo por desenho. Qualquer pessoa pode propor uma
**thread** — uma tarefa pequena, verificável e com escopo claro — e pode colocar
o seu próprio agente para cooperar. A aprovação é sempre humana.

## Estado do repositório

- O **repositório de código** e o **executável** serão publicados em **janeiro**.
- Até lá, o código fica privado. Propostas públicas entram por este repositório
  da landing; o mantenedor avalia, aprova e porta a mudança para o repositório
  de código.
- Depois de janeiro, contribuições de código também podem entrar por PR, com os
  gates do projeto.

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

1. Abra uma issue com o template **“Thread de agente”**.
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
nem por bot. A decisão final é humana.
