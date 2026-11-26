# Leitura do WhatsApp Web

A extensão lê a conversa **aberta** no WhatsApp Web e envia as mensagens para o
console local. Não envia nada e não altera a conversa.

## Fluxo

1. `src/whatsapp/reader.js` observa o DOM de `https://web.whatsapp.com/*`.
2. A cada mudança (com debounce de 1,5 s), extrai as últimas 40 mensagens de texto
   da conversa atual: direção, autor, texto, horário e o `data-id` do WhatsApp.
3. O content script envia para o background (`wa-snapshot`).
4. O background faz `POST http://127.0.0.1:8790/api/whatsapp/ingest`.
5. O console grava em `whatsapp_messages`, classifica e mostra em **Mensagens →
   Conversas**.

## Classificação

Regras determinísticas, sem LLM nesta versão:

| Tipo | Exemplos |
|---|---|
| Reclamação | faltou, errado, frio, atrasou, reclamar |
| Pagamento | pix, paguei, comprovante, transferi, recebi |
| Pedido | quero, pedido, marmita, prato, bebida, entrega |
| Dúvida | horário, endereço, quanto, aceita, taxa |
| Saudação | oi, olá, bom dia, boa tarde |
| Outro | sem palavra-chave |

Cada mensagem guarda tipo, confiança, sentimento, resumo e `needs_attention`.
Pagamento **recebido** (direção `in`) e reclamações entram na fila de atenção.

## Privacidade e limites

- Apenas a conversa aberta é lida; o histórico completo não é varrido.
- Só texto: mídia e áudio ficam de fora.
- O conteúdo fica no banco local; não há envio para nuvem.
- A extensão precisa do console no ar em `127.0.0.1:8790`; se ele estiver desligado,
  o background descarta a tentativa e o próximo ciclo reenvia.
- A classificação é uma triagem; a confirmação de pagamento continua humana.
