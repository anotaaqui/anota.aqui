# Segurança

## Reportar

Abra um relato privado (security advisory) no repositório ou envie e-mail para o mantenedor. Não abra issue pública com detalhe explorável.

Inclua: versão, sistema, passos de reprodução, impacto e, se houver, prova de conceito mínima.

## Credenciais

- Tokens do Mercado Pago ficam apenas no banco local, cifrados com DPAPI no Windows (`dpapi:`); nunca são versionados nem devolvidos pela API do console.
- Nenhum segredo é gravado em código, configuração de CI ou variável de ambiente do repositório.
- `python tools/check-secrets.py` varre os arquivos versionados atrás de tokens do Mercado Pago, GitHub, chaves privadas e segredos colados. Roda no CI a cada push.

## Invariantes que nunca serão flexibilizados

1. **Não existe envio de mensagem no WhatsApp.** Só `compose` (copiar + preencher o campo). Verificar com `python tools/check-invariants.py`.
2. **Agente não move dinheiro**: `paid_confirmed`, `canceled` e `refunded` exigem ator humano.
3. **Preço calculado no core**, nunca pelo modelo.
4. **Sem screenshot** e sem `eval` exposto por padrão.
5. **Permissões mínimas**: o Firefox usa perfil dedicado e a porta BiDi só escuta em loopback (`127.0.0.1:9222`).

## Fora de escopo conhecido

- Automação de envio no WhatsApp (por decisão de produto e por ToS).
- Suporte a impressora fiscal.
- Multi-tenant no MVP.

## Dependências

O companion usa Python e a biblioteca padrão no MVP. A leitura via BiDi não carrega código remoto na página.
