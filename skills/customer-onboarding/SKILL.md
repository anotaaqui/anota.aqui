---
name: Cadastro de cliente
description: Cria ou atualiza o cliente pelo telefone e abre a primeira conversa na caixa de saída.
---

# Cadastro de cliente

## Passos

1. Normalize o telefone para dígitos com DDI (ex.: `5511999990000`).
2. `customers.ensure` com `phone_e164` e, se souber, `name`.
3. Guarde o `customer_id` retornado — todos os itens da caixa usam esse id.
4. Enfileire a primeira mensagem no tema adequado (`pedido` para dúvida, `suporte` para contato livre).

## Regras

- Telefone é a chave única; não crie duplicata com formatação diferente.
- Não sobrescreva nome existente com vazio.
- Nunca enfileire mensagem de marketing sem `marketing_opt_in` registrado (fora do MVP).
