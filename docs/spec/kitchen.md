# Spec — Cozinha (roteamento, KDS e impressão)

## Cadastro

Cada item e cada modificador aponta para um **local de produção** (`stations`): chapa, fritadeira, bar, montagem, expedição.

## Despacho

Ao entrar em `dispatched`:

1. O core divide o pedido por `station_id` do item (e do modificador, quando configurado).
2. Gera `print_jobs` com chave idempotente `(order_id, station_id, revision)`.
3. Publica o mesmo pedido no KDS.

## Impressão

- Renderizador ESC/POS: init, alinhamento, negrito, dupla largura, feed, corte, gaveta.
- Largura por template: 42 (Bematech), 44 (Elgin), 48 (Epson/POS-80).
- Vias configuráveis; agrupar itens iguais; preços opcionais.
- `print_ticket_changes`: cancelamento ou observação gera via de correção, não nova comanda.
- Reimpressão explícita incrementa `revision`; nunca duplica por reload de tela.

## KDS

- Colunas por etapa: **Pendente → Iniciado → Concluído → Despachado**.
- Por setor; uma tela pode filtrar por canal e por etapa.
- Timer por item, alerta sonoro e contador de atrasados.
- All-day view: total por item em produção.
- Bump não reimprime.

## Transporte

| Ordem | Transporte | Observação |
|---|---|---|
| 1 | RAW spooler (Windows) | usa driver do fabricante; sem Zadig |
| 2 | TCP 9100 | sem driver; exige rede na impressora |
| 3 | Serial / Web Serial | Firefox 151+ |

## Aceite

- Pedido pago → comanda por setor em ≤ 2 s, exatamente uma vez.
- Duas abas do console abertas não duplicam comanda.
- Preview de 48 colunas idêntico ao papel.
- Falha de impressão entra em fila de retry com motivo legível.
