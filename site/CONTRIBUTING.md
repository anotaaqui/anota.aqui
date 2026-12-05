# Como contribuir com o anota.aqui

O anota.aqui é um console local de operação para restaurantes. O código é MIT e
o projeto é colaborativo — mas cada contribuição entra por **aprovação humana**.

## Estado do lançamento

- O repositório de código é público:
  <https://github.com/anotaaqui/anota.aqui>.
- A instalação é pelo código; não há instalador/setup.exe.
- Contribuições de código entram por **PR**, com CI verde e **1 aprovação do
  code owner**. **Colaborador não tem escrita**: fork + PR. Nenhum commit direto
  em `main`; só o mantenedor faz o merge depois de avaliar. As threads também
  podem ser abertas nas issues do repositório de código.
- O mantenedor revisa e aprova. Nada é mesclado automaticamente.

## Como propor

1. Escolha o template de issue:
   - **Thread de agente** — uma melhoria pequena e verificável.
   - **Acesso à base** — pedido de recorte de dados.
   - **Lista de espera** — aviso do lançamento.
   - **Problema ou ideia** — bug, dúvida ou sugestão.
2. Descreva objetivo, contexto, proposta e como testar.
3. Não inclua segredos, tokens, `.env`, bancos locais ou dados pessoais.
4. Aguarde a revisão. O label `aguardando-aprovacao` indica a fila.

## O que não entra

- Envio automático de mensagens no WhatsApp.
- Movimentação de dinheiro, cancelamento ou confirmação de Pix por agente.
- Preço calculado pelo modelo.
- Screenshot como ferramenta de agente; `eval` exposto.
- Conteúdo que exponha pessoas ou dados pessoais.
- Qualquer segredo.

## Documentos

- [`community/AGENTES.md`](community/AGENTES.md) — threads e agentes.
- [`community/DADOS.md`](community/DADOS.md) — base e acesso.
- [`community/THREADS.md`](community/THREADS.md) — modelo de thread.
- [`INSTALL_AGENT.md`](INSTALL_AGENT.md) — roteiro de instalação.

## Aprovação

Nada é mesclado automaticamente. O mantenedor aprova, pede ajustes ou recusa com
justificativa. O objetivo é melhorar o produto sem quebrar a operação de quem
está no turno.
