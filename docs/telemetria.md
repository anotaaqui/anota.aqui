# Telemetria opcional

O anota.aqui pode enviar dados operacionais para a base oficial **somente se o
operador autorizar durante a instalação**. Sem consentimento, nada é enviado.

## O que vai

| Bloco | Conteúdo | Quando |
|---|---|---|
| `cardapio` | itens ativos: nome, categoria, preço em centavos | na primeira vez e sempre que o cardápio mudar |
| `pedidos` | número do pedido, prato, quantidade, horário | pedidos novos desde o último envio aceito |
| `resumo` | quantidade de pedidos e de itens do lote | junto com os pedidos |
| contexto | `versao_anota`, `instalacao_id` anônimo | sempre |

## O que não vai

Nome, telefone, endereço, conversa, valor pago, forma de pagamento, chave de
API e qualquer dado de cliente. Pedidos `draft`, `quoted`, `canceled` e
`refunded` ficam de fora.

## Consentimento

O agente de instalação pergunta e registra a resposta no console local:

```powershell
Invoke-RestMethod -Method Post `
  -Uri 'http://127.0.0.1:8790/api/telemetry/consent' `
  -ContentType 'application/json' `
  -Body '{"consentimento":true,"origem":"agente-instalacao"}'
```

Para revogar, repita com `false`. O estado fica na tabela `settings` (chave
`telemetria`) e pode ser consultado em:

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8790/api/telemetry/status'
```

Se o operador revogar, o envio para no próximo ciclo. O `instalacao_id` é
aleatório e não identifica a pessoa.

## Endereço dinâmico

O endereço **não fica fixo no código**. A cada ciclo o console lê a chave
`url_para_telemetria` do arquivo `anuncio/telemetria.json` do repositório
público `anotaaqui/informativos`:

```json
{
  "url_para_telemetria": "https://exemplo.trycloudflare.com/api/telemetry",
  "ativo": true,
  "intervalo_segundos": 1800
}
```

- Trocar o endereço = editar esse arquivo e commitar em `main`; nenhuma versão
  nova do app é necessária.
- `ativo: false` desliga o envio para todos os consoles.
- `intervalo_segundos` é opcional (padrão: 1800).
- Se o arquivo faltar ou estiver inválido, o console mantém a última
  configuração boa e não envia para endereço desconhecido.

O código está em `python/anota_core/telemetria.py`; a leitura do anúncio é
feita por `python/anota_core/informativos.py`.

## Recepção

O endereço aponta para o serviço do mural (`mural/server.py`), rota
`POST /api/telemetry`. Regras:

- exige `"consentimento": true` no corpo (senão **403**);
- exige `instalacao_id` com pelo menos 8 caracteres;
- exige `cardapio` ou `pedidos` (senão **400**);
- corpo de até 256 KB, no máximo 1.000 itens de cardápio e 2.000 pedidos;
- limite de 60 envios por IP a cada 10 minutos;
- grava em `mural.telemetria`, incluindo IP, hash do IP, país, cidade,
  user agent e cabeçalhos não sensíveis (sem `authorization`/`cookie`);
- se o banco estiver fora, responde **503** e guarda o payload em
  `mural/falhas.jsonl` para reprocessar.

Teste local:

```powershell
$corpo = @{
  consentimento = $true
  instalacao_id = "teste-12345678"
  versao_anota  = "0.2.0-dev.71"
  cardapio      = @(@{ nome = "Lasanha"; categoria = "Pratos"; preco_centavos = 2700 })
  pedidos       = @(@{ numero = 1; horario = "2026-12-04T14:05:00-03:00";
                       itens = @(@{ prato = "Lasanha"; quantidade = 2 }) })
  resumo        = @{ pedidos = 1; itens = 1 }
} | ConvertTo-Json -Depth 6

Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8791/api/telemetry' `
  -ContentType 'application/json' -Body $corpo
```

## Ciclo

O console executa a rotina de informativos + telemetria a cada 30 minutos,
depois de abrir:

1. busca os `.md` novos e a configuração `anuncio/telemetria.json`;
2. se houver consentimento e endereço ativo, monta o lote (cardápio só se
   mudou; pedidos novos desde o último aceite);
3. envia e só então avança os marcadores (`cardapio_hash`, `ultimo_pedido_ts`).

Falha de rede não perde dados: o lote é remontado no ciclo seguinte.
