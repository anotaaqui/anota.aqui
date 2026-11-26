# Gastos

Gestão das saídas do restaurante, dentro do painel do Mercado Pago.

## Por que não existe sincronização JSON de saídas

A API de Pagamentos do Mercado Pago devolve apenas cobranças em que a conta é
recebedora. O filtro `payer_id` é rejeitado (`attribute payer_id is not a
possible param`) e não há endpoint público de movimentações da conta.

O caminho oficial é o relatório **Dinheiro em conta** (Relatórios e faturamento →
Dinheiro em conta), disponível em CSV. O painel importa esse arquivo.

## Entradas

1. **Lançamento manual** — para contas pagas fora do Mercado Pago (dinheiro, outro
   banco, boleto). Informa descrição, valor, data, fornecedor, CPF/CNPJ e categoria.
2. **Importação do extrato** — o CSV é lido no navegador e enviado em base64. O
   servidor aceita UTF-8 ou Windows-1252, detecta `,` ou `;` e mapeia cabeçalhos em
   português ou inglês (por exemplo `TRANSACTION_AMOUNT` ou `valor`).

Regras da importação:

- só entram linhas de **saída**: valor negativo ou tipo de movimentação de débito,
  transferência enviada, saque, Pix enviado, estorno, contestação ou chargeback;
- vendas, liquidações e entradas são ignoradas;
- a chave de deduplicação é o `SOURCE_ID`; reimportar atualiza valor, data e
  descrição sem duplicar;
- o arquivo é limitado a 4 MB.

## Classificação

### Tipo de pessoa

O documento decide:

| Documento | Tipo |
|---|---|
| 14 dígitos | `pj` (CNPJ) |
| 11 dígitos | `pf` (CPF) |
| ausente | tenta o nome (LTDA, EIRELI, S.A., comércio, distribuidora, atacado...) |
| incerto | `unknown` |

O operador pode forçar o tipo no lançamento ou na classificação.

### Categoria

Ordenação da decisão:

1. categoria informada manualmente;
2. categoria padrão do fornecedor;
3. regra automática por palavra-chave na descrição;
4. sem categoria.

Regras são pares `palavra-chave → categoria`, avaliados do padrão mais longo para o
mais curto. Exemplos semeados: `cerveja`, `bebida`, `distribuidora` → Bebidas;
`embalagem`, `sacola` → Embalagens; `aluguel`, `energia` → Aluguel e utilidades.

### Regra dura

Gasto com pessoa jurídica **exige categoria**. A validação vale para lançamento
manual e classificação (`gasto para CNPJ exige categoria`). Importações podem
chegar sem categoria: o painel mostra o aviso, a contagem na aba **Gastos** e o
filtro **Sem categoria**.

## Painel

- KPIs: total, pessoa jurídica, pessoa física, ticket médio, sem categoria e
  importados.
- Quebra por categoria e por fornecedor.
- Filtros por período (7/30/90 dias), tipo de pessoa, categoria e busca textual.
- Classificação de qualquer saída, com opção de criar regra a partir da descrição.

## Limitações atuais

- O relatório é gerado manualmente no Mercado Pago. A geração e o download via API
  (`POST /v1/account/settlement_report`) ainda não estão automatizados.
- O CSV não traz, em todos os casos, o nome e o documento do recebedor. Quando não
  vier, o operador associa o fornecedor na classificação.
- Sem conciliação bancária automática de saídas feitas fora do Mercado Pago.
