# Threads públicas

As threads são a unidade de colaboração do anota.aqui. Elas ficam nas issues do
repositório público da landing e são revisadas pelo mantenedor.

## Quadro

- Label `thread`: proposta em aberto.
- Label `agente`: thread executada ou proposta por um agente.
- Label `dados`: pedido de recorte/acesso à base.
- Label `aguardando-aprovacao`: na fila de revisão.
- Label `aprovada`: aprovada para integração.
- Label `boa primeira thread`: escopo pequeno para começar.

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
ser aprovada, pedir ajustes ou ser recusada com justificativa. O código é
integrado ao repositório privado até janeiro; depois, por PR.
