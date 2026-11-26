# Triagem por LLM

Duas camadas, nesta ordem:

1. **Regras** — sempre executadas no ingest. Classificam tipo, sentimento,
   resumo e atenção por palavras-chave.
2. **LLM** — opcional, configurável em **Ajustes → Triagem com LLM**.

Quando o LLM está ligado, cada mensagem nova entra na fila (`llm_status = pending`),
o worker envia lotes de até 20 para a API compatível com OpenAI e atualiza tipo,
sentimento, resumo, confiança e atenção. O selo no console muda de **regras** para
**LLM**.

## Sugestão de resposta

Com o LLM ligado, cada conversa em **Mensagens → Conversas** ganha
**Sugerir resposta**. O modelo recebe o nome do contato, as últimas 12 mensagens
e um resumo do cardápio, e devolve uma resposta curta em português.

O texto aparece em um campo editável. **Usar e preencher** copia o texto e
cola no campo da conversa via BiDi (Ctrl+V), sem apertar Enter. O atendente
revisa e envia manualmente. Se a conversa aberta for outra, o companion abre a
conversa pelo telefone (`/send?phone=`, sem `text`) antes de preencher.

Regras do prompt: não inventar item, preço, prazo ou confirmação de pagamento;
pedir informação quando faltar; reconhecer reclamação; sem emojis ou markdown.

## Tipo de contato

Cada conversa pode ser marcada como **cliente**, **fornecedor** ou **outro** no
cabeçalho de Mensagens. A escolha fica em `settings` (`wa.kind:<customer_id>`) e
sobrevive a reinícios.

Somente **cliente** recebe sugestão de resposta, cardápio com imagens e detecção
de pedido. A LLM também devolve `should_reply: false` e um motivo quando a
conversa não é atendimento de cliente; o console mostra o motivo e não oferece
resposta.

## Detecção de pedido

Com o LLM ligado, **Detectar pedido** lê a conversa, o cardápio e os pedidos
recentes do cliente e propõe:

- `new_order`, `repeat_order` (mesmo pedido de antes) ou `order_update`;
- itens por ID, quantidade e observações por item (sem cebola, adicional,
  ponto da carne);
- observação geral, entrega/retirada;
- desconto ou total somente se o cliente/atendente informou explicitamente.

O companion valida os IDs no banco, recalcula preço unitário, subtotal, desconto
e total e cria um **rascunho** em Pedidos. A LLM nunca devolve preço. A cozinha só
recebe o pedido depois do pagamento confirmado; os detalhes seguem nos itens.

## Configuração

| Campo | Padrão |
|---|---|
| Ativado | desligado |
| Provedor | DeepSeek |
| Modelo | `deepseek-chat` |
| Base URL | `https://api.deepseek.com` |
| API key | cifrada com DPAPI, só o final é exibido |

A chave nunca é devolvida pela API. `Testar conexão` faz uma classificação curta;
`Reprocessar erros` devolve à fila as mensagens que falharam.

## Prompt e contrato

O sistema instrui o modelo a não inventar pedido, item, valor ou pagamento,
distinguir mensagens do cliente (`in`) e do atendente (`out`) e responder apenas
JSON:

```json
{"items":[{"id":"...","kind":"order","sentiment":"neutral",
           "summary":"Cliente quer uma marmita.","needs_attention":false,
           "confidence":0.9}]}
```

Categorias: `order`, `payment`, `question`, `complaint`, `greeting`, `other`.

## Privacidade

Ao ativar o LLM, o **texto das mensagens é enviado ao provedor configurado**
(DeepSeek). Sem o LLM, a triagem é local por regras. Desligue a opção se o
restaurante não permitir esse processamento; a política de privacidade do site
registra essa escolha.

## Limites

- O worker processa até 20 mensagens por rodada; falhas ficam em `error` até
  `Reprocessar erros`.
- O LLM não envia mensagens nem confirma pagamento; apenas classifica.
- A chave fica no banco local, cifrada; o teste e o worker usam a mesma chave.
