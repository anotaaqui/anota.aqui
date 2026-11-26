---
name: Despacho no WhatsApp
description: Explica e conduz o fluxo humano de copiar, inserir e enviar no WhatsApp. Não envia nada.
metadata:
  opencode/autoinvoke: false
---

# Despacho no WhatsApp

Este fluxo é do **operador**, não do modelo. Carregue esta skill para explicar o processo ou diagnosticar bloqueios.

## Fluxo

1. No console, o operador clica no item da caixa de saída.
2. O sistema copia o texto e insere no campo da conversa certa (WhatsApp Web).
3. O operador revisa e aperta Enter **no WhatsApp**.
4. O item sai de "não respondida" e vira `sent`.

## Bloqueios comuns

| Código | O que fazer |
| --- | --- |
| `composer_not_empty` | Limpar ou enviar o que já está no campo |
| `wrong_chat` | Abrir a conversa do cliente correto |
| `not_logged_in` | Ler o QR Code do WhatsApp Web |
| `tab_missing` | Abrir o WhatsApp Web nesta janela |
| `insert_failed` | Usar o texto que está no clipboard e colar manualmente |
| `theme_locked` | Tema em modo "somente clipboard" |

## Limites

- Não existe ferramenta de envio no produto. Não tente clicar em enviar nem simular Enter.
- Sem screenshot: a conferência é por cabeçalho da conversa e conteúdo do campo.
