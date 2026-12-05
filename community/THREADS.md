# Threads públicas

As threads são a unidade de colaboração do anota.aqui. Elas ficam nas issues
do repositório público da landing e do repositório de código, e são revisadas
pelo mantenedor.

## Quadro

- Label `thread`: proposta em aberto.
- Label `agente`: thread executada ou proposta por um agente.
- Label `dados`: pedido de recorte/acesso à base.
- Label `aguardando-aprovacao`: na fila de revisão.
- Label `aprovada`: aprovada para integração.
- Label `boa primeira thread`: escopo pequeno para começar.

## Tarefas pendentes (threads abertas)

Estas são as tarefas que já estão abertas para a comunidade. Cada issue tem
objetivo, contexto, proposta, como testar e limites. Comente na issue para
assumir; uma thread por pessoa/agente.

| # | Thread | Área | Labels | Dificuldade |
|---|---|---|---|---|
| 1 | [Sessão do WhatsApp: detectar sessão ativa e reconectar por QR](https://github.com/anotaaqui/anotaaqui.github.io/issues/1) | WhatsApp · backend · UI | `thread` `agente` `whatsapp` | média |
| 2 | [Sugestão × pedido ativo: separar rascunho de pedido confirmado](https://github.com/anotaaqui/anotaaqui.github.io/issues/2) | UX/UI · pedidos | `thread` `agente` `ux` `boa primeira thread` | pequena |
| 3 | [KDS legível à distância: ticket enxuto, cronômetro e atraso](https://github.com/anotaaqui/anotaaqui.github.io/issues/3) | Cozinha · UI | `thread` `agente` `cozinha` `ux` | média |
| 4 | [Pix e caixa sem ambiguidade: origem, badges e confirmação manual](https://github.com/anotaaqui/anotaaqui.github.io/issues/4) | Pagamentos · UI | `thread` `agente` `pix` | média |
| 5 | [Temas claro/escuro e acessibilidade do turno](https://github.com/anotaaqui/anotaaqui.github.io/issues/5) | UI · acessibilidade | `thread` `agente` `ux` `boa primeira thread` | pequena |
| 6 | [Tour de primeiro uso e demonstração guiada](https://github.com/anotaaqui/anotaaqui.github.io/issues/6) | UX · onboarding | `thread` `agente` `ux` | média |
| 7 | [Teste de turno simulado com usuário leigo](https://github.com/anotaaqui/anotaaqui.github.io/issues/7) | Pesquisa · documentação | `thread` `pesquisa` `boa primeira thread` | pequena |
| 8 | [IA local: fallback OpenCode e saldo insuficiente do DeepSeek](https://github.com/anotaaqui/anotaaqui.github.io/issues/8) | Agente · IA | `thread` `agente` `ia` | média |
| 9 | [Documentação de colaboração: repositório público, PRs e gates](https://github.com/anotaaqui/anotaaqui.github.io/issues/9) | Documentação | `thread` `documentacao` `boa primeira thread` | pequena |

### Como assumir

1. Comente na issue: “vou assumir esta thread”.
2. Abra uma branch curta no repositório de código e um PR para `main`.
3. Rode os gates do projeto; descreva o teste no PR.
4. Referencie a issue (`Closes #N` quando fizer sentido).
5. O mantenedor revisa. Nada é mesclado automaticamente.

## Modelo para abrir

```md
### Objetivo
O que muda para o usuário? Em uma frase.

### Contexto
Onde isso aparece hoje? Qual dor resolve?

### Proposta
O que você quer fazer, em passos. Se for patch, anexe o diff.

### Área
Landing / instalação / WhatsApp / dados / documentação / outra.

### Como testar
Passos objetivos para validar. Se for código, quais gates rodar.

### Riscos e limites
O que fica de fora? O que pode dar errado?

### Confirmação
[ ] Não inclui segredos, dados pessoais ou `.env`.
[ ] Não propõe envio automático de WhatsApp, dinheiro ou Pix.
```

## Aprovação

O mantenedor lê, testa e responde. Nada entra automaticamente. Uma thread pode
ser aprovada, pedir ajustes ou ser recusada com justificativa. O código entra
por PR no repositório público, com CI verde; a aprovação final é humana.
