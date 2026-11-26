# Spike — composição no campo (sem envio)

Prova que é possível copiar e escrever no campo de uma conversa **sem enviar**, e que as guardas impedem estragos.

## Rodar

```powershell
python -m http.server 8787
# abra http://127.0.0.1:8787/spikes/compose/fixture.html
```

A página roda os testes ao carregar e mostra PASS/FAIL. Também expõe `window.__TEST_RESULTS__` para inspeção automatizada.

## O que é testado

| Teste | Garante |
|---|---|
| normalização | NBSP, zero-width e CRLF não quebram a comparação |
| telefone | `+55 11 …` casa com `11999…` |
| cabeçalho | conversa de outro cliente é bloqueada (`wrong_chat`) |
| campo ocupado | nada é sobrescrito (`composer_not_empty`) |
| tema só clipboard | inserção bloqueada (`theme_locked`) |
| item já inserido | não recompõe (`already_inserted`) |
| inserção | texto entra no campo e **nenhuma mensagem é enviada** |
| multilinha | quebras preservadas, sem disparar envio |

## Técnica

1. `el.focus()` + caret no fim.
2. `document.execCommand("insertText", false, texto)` — dispara `input` de verdade e funciona com editores React.
3. Fallback: `ClipboardEvent("paste")` sintético com `DataTransfer`.
4. Nunca: `KeyboardEvent`, clique em enviar, `submit`, limpar o campo.

## Limite deste spike

O editor do WhatsApp Web é mais complexo que um `contenteditable` simples. Este fixture valida a técnica e as guardas, **não** a compatibilidade real. A validação final exige sessão logada do usuário e está registrada como pendência no roadmap.

## Evidência

Executado no navegador do OpenCode (Chromium): **12 testes, 0 falhas, nenhum erro de console**.

Ainda pendente: Firefox real e o editor do WhatsApp Web (sessão logada do usuário).

## Se falhar no WhatsApp real

Degradação prevista: modo "somente clipboard" por tema. O fluxo continua: o operador cola e envia; o item ainda muda para `sent`.
