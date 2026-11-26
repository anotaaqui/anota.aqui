# ADR 0012 — Política de confirmação de pagamento

**Status:** aceito

## Contexto

O produto precisa de dois caminhos de confirmação:

1. **Declaração do administrador** — o operador diz "recebi o Pix" e a LLM registra isso como evidência.
2. **Mercado Pago** — confirmação automática por polling da API.

Os dois não podem coexistir: permitir que a LLM aceite uma declaração enquanto um provedor automático está ativo abriria uma porta para confirmação indevida.

## Decisão

`payment_settings.mode` tem dois valores:

- `manual`: declaração do administrador permitida se `allow_admin_declaration = 1` (configurável em Admin).
- `mercadopago`: declaração **sempre desabilitada**, garantido por `CHECK (mode <> 'mercadopago' OR allow_admin_declaration = 0)` no banco. A UI desabilita o toggle e o core rejeita a chamada mesmo que alguém tente forçar.

### Quem pode confirmar

| Ator | Como | Regra |
|---|---|---|
| `human` (admin) | declaração ou botão do painel | precisa estar em `admin_ids_json` |
| `provider` | resposta verificada da API | `evidence.verified` e valor exatamente igual ao total |
| `agent` | nunca | `requires_human` |
| `system` | nunca | `requires_human` |

A LLM **registra** a declaração do admin; ela não decide sozinha. O evento guarda `actor=human`, `actor_ref=declared_by`, `run_id` da sessão e o texto declarado.

### Tool condicional

`payments.declare_paid` é a única tool de pagamento exposta ao agente, e só aparece em `tools/list` quando `mode=manual` **e** `allow_admin_declaration=1`. Em `mercadopago` ela não existe para o modelo — não é permissão, é ausência.

## Credenciais

Access Token do Mercado Pago é write-only, cifrado com DPAPI (ou base64 com aviso fora do Windows), nunca devolvido pela API, nunca logado, nunca exposto ao agente. `payments.configure_mercadopago` é `exposedToAgent: false`.

## Mercado Pago no MVP

- Sem webhook: polling de `GET /v1/payments/{id}` a cada 8–10 s enquanto a cobrança estiver pendente.
- `external_reference = order_id`; `X-Idempotency-Key` por pedido; uma cobrança `pending` por pedido.
- Pix da API: 0,99% por transação, liquidação na hora.

## Consequências

- A confirmação por declaração é auditável e reversível por decisão de produto, mas continua sendo o elo mais fraco; o padrão recomendado é migrar para Mercado Pago assim que a conta estiver ativa.
- O modo manual não movimenta dinheiro: só registra a evidência declarada.
- `orders.payment_method` continua `pix_static` para ambos; a distinção fica em `payment_charges.provider` e `payment_events.source`.
