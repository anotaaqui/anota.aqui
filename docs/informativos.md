# Informativos da comunidade

O console consulta o repositório público `anotaaqui/informativos` a cada
**30 minutos** e transforma cada `.md` novo em uma notificação local.

## Fonte

- Repositório: `https://github.com/anotaaqui/informativos` (branch `main`).
- Fonte no produto: `informativos/` (README, modelo e o primeiro aviso).
- Enquanto o repositório público não existir, o console trata como
  "sem informativos" e segue normal (HTTP 404 é silencioso).

## Como funciona

1. `python/anota_core/informativos.py` lista o conteúdo via API do GitHub.
2. Para cada arquivo ainda não visto, baixa o conteúdo e lê o frontmatter.
3. `alerts.add(kind="system", ref="informativo:<sha>")` grava na central de
   notificações. O índice único `(kind, ref)` impede duplicata.
4. O estado da última verificação fica em
   `%LOCALAPPDATA%\anota.aqui\informativos.json` (30 min de intervalo).
5. Avisos expirados ou agendados para o futuro não entram.

## Formato

```md
---
title: Título curto
date: 2026-12-04
expires: 2027-01-31
severity: info
---

Corpo curto, em texto. Sem HTML, sem dados pessoais, sem promessa de envio.
```

## Operação

- Verificação automática: thread `_informativos_loop` no servidor, com 20 s de
  atraso inicial e ciclo de 30 min.
- Verificação manual: **Configurações → Sistema → Informativos → Verificar agora**
  (`POST /api/informativos/sync`).
- Desligar: `ANOTA_INFORMATIVOS=0`.
- Trocar repositório: `ANOTA_INFORMATIVOS_REPO` e `ANOTA_INFORMATIVOS_BRANCH`.

## Segurança

- O informativo é exibido ao operador; não dispara WhatsApp, cobrança ou
  confirmação de pagamento.
- O corpo é limpo (markdown básico) e cortado em 2.000 caracteres.
- Falha de rede, limite do GitHub ou arquivo inválido não derrubam o console.
