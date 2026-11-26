# ADR 0007 — Sem screenshot; observação estruturada

**Status:** aceito

## Contexto

O plugin de referência usava screenshot como primitivo de observação. É caro em tokens, lento, vaza conteúdo visual e não diz ao agente qual elemento clicar.

## Decisão

Nenhuma captura de tela. A observação é uma escada: árvore semântica (`observe.dom`), texto, estado de formulário, diff de mutação e resumo de rede. Onde o DOM não basta, `world: "MAIN"` (nativo, desde Firefox 128) cobre estado JS e interceptação de `fetch`/`XHR`.

## Consequências

- Menos tokens e menos vazamento; mais precisão para agir.
- Depuração visual passa a depender de bbox + estilos computados + preview textual.
- WebDriver BiDi entra apenas para portais que exijam rede/corpo de resposta, fora do MVP.
