# Informativos do anota.aqui

Avisos curtos para **todos os consoles** do anota.aqui. O console consulta este
repositório a cada **30 minutos** e transforma cada arquivo `.md` novo em uma
notificação local, na central de notificações do operador.

## Como publicar um aviso

1. Crie um arquivo `AAAA-MM-DD-assunto.md` na raiz deste repositório.
2. Escreva o frontmatter e um corpo curto (até ~1.200 caracteres).
3. Faça commit na branch `main`. O console busca pelo SHA do arquivo, então
   editar um aviso já publicado **não** gera notificação duplicada.

```md
---
title: Novo módulo de informativos
date: 2026-12-04
expires: 2027-01-31
severity: info
---

O console agora recebe avisos da comunidade a cada 30 minutos.
Nada é enviado a clientes: o aviso aparece só para o operador.
```

## Campos do frontmatter

| Campo | Obrigatório | Uso |
|---|---|---|
| `title` | recomendado | Título curto da notificação (até 120 caracteres). |
| `date` | opcional | Data de publicação (`AAAA-MM-DD`). Datas futuras ficam agendadas. |
| `expires` | opcional | Data em que o aviso deixa de ser exibido. |
| `severity` | opcional | `info` (padrão), `warn` ou `bad`. |

## Regras

- **Nada de segredo**: sem chaves, tokens, telefones, e-mails ou dados pessoais.
- **Sem promessa de envio**: o informativo é lido pelo operador; o app não
  envia WhatsApp, não cobra e não confirma pagamento.
- **Arquivos ignorados**: `README.md` e nomes que começam com `_` ou `.`.
- **Um assunto por arquivo**. Corrija erros com um novo arquivo, se necessário.
- **Sem HTML/JS**: o corpo é exibido como texto simples.

## Como o console consome

- Lista: `https://api.github.com/repos/anotaaqui/informativos/contents/?ref=main`
- Conteúdo: `download_url` de cada arquivo.
- Deduplicação: `sha` do arquivo, guardado em `notifications.ref`.
- Falha de rede ou repositório ausente não quebra o console: ele tenta de novo
  no próximo ciclo.
- Verificação manual: **Configurações → Sistema → Informativos → Verificar agora**.

## Telemetria (endereço dinâmico)

A pasta `anuncio` guarda a configuração que os consoles leem no mesmo ciclo:

```json
{
  "url_para_telemetria": "https://exemplo.trycloudflare.com/api/telemetry",
  "ativo": true,
  "intervalo_segundos": 1800
}
```

- `url_para_telemetria` é o endereço que recebe a telemetria **somente** dos
  consoles em que o operador autorizou o compartilhamento na instalação.
- Trocar o endereço não exige versão nova do app: basta atualizar
  `anuncio/telemetria.json` e commitar em `main`.
- `ativo: false` desliga o envio para todos os consoles.
- O que vai e o que não vai está em `docs/telemetria.md` no repositório do
  produto.

## Publicação

Este conteúdo é a fonte no repositório do produto. O repositório público deve
ser `anotaaqui/informativos` (branch `main`). Enquanto ele não existir, o
console trata como "sem informativos" e segue normal.
