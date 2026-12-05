# Spec — Sessão do WhatsApp: detecção e reconexão por QR

**Status:** planejado (não implementado)
**Data:** 2026-12-05
**Escopo:** console local `anota.aqui` (porta 8790)

## 1. Objetivo

Dar ao operador uma forma explícita de:

1. ver se a sessão do WhatsApp Web está **ativa**, **aguardando QR** ou
   **desconectada**;
2. pedir um **novo QR code** em Configurações quando a sessão cair;
3. acompanhar a reconexão até o estado **ativo**, sem reiniciar o console.

Hoje o console lê o WhatsApp por WebDriver BiDi (Firefox dedicado, porta 9222)
e não expõe estado nem QR na interface. Quando a sessão cai, o operador não tem
ação possível dentro do app.

## 2. Estado atual (medido no código)

| Peça | Onde | Comportamento |
|---|---|---|
| Transporte | `python/anota_core/whatsapp/bidi.py` | `run_forever` conecta em `ws://127.0.0.1:9222/session`, acha/cria a aba do WhatsApp Web e lê o DOM |
| Contexto | `_whatsapp_context` / `_create_whatsapp_context` | usa a aba existente ou cria uma nova |
| Leitura | `_evaluate`, `scanner`, `composer` | depende da sessão já logada; não verifica login |
| Prontidão | `composer.mark_reader` / `is_ready` | indica BiDi conectado, não sessão do WhatsApp |
| Dados | `whatsapp_inbound.overview` | devolve conversas; não devolve estado da sessão |
| UI | `web/app.js` → Configurações → Atendimento | só triagem/LLM e resposta automática; sem status/QR |
| Rotas | `web/server.py` | `/api/whatsapp/*` cobre mensagens, sugestão, envio assistido e cardápio; sem sessão |

O Firefox dedicado fica em `%LOCALAPPDATA%\anota.aqui\firefox-profile` e é
aberto pelo atalho/`scripts/start-all.ps1` com `--remote-debugging-port 9222`
(script de boot não deve ser alterado).

## 3. Sobre reutilizar a auth do “Retrato CNPJ”

Sessão do WhatsApp Web é **cookie + localStorage do perfil do navegador**. Não
é uma credencial portátil: não dá para copiar a sessão do Chrome/perfil do
“Retrato CNPJ” para o Firefox dedicado do anota.aqui sem violar o modelo de
segurança do WhatsApp.

Decisão deste plano:

- **Não** copiar cookies, `localStorage` ou o perfil do outro projeto.
- **Não** trocar o transporte do console para o Chrome do “Retrato CNPJ” neste
  plano; isso exigiria um backend CDP e uma decisão de arquitetura separada.
- O caminho suportado é **vincular a mesma conta** como um novo dispositivo no
  Firefox do anota.aqui via QR. O WhatsApp permite vários dispositivos
  conectados; a sessão do outro projeto continua intacta.
- Se o número/conta desejado não for o que já está no perfil do anota.aqui, o
  QR resolve: basta escanear com o celular da conta certa.

## 4. Estados da sessão

```
offline ──(BiDi conecta)──> desconectado
desconectado ──(pedir QR)──> aguardando_qr
aguardando_qr ──(QR lido)──> conectando
conectando ──(chat list)──> ativo
aguardando_qr ──(expirou/rotacionou)──> aguardando_qr (novo QR)
ativo ──(logout/device removido)──> desconectado
qualquer ──(Firefox fecha)──> offline
```

- `offline`: BiDi/Firefox indisponível. A UI orienta a abrir o atalho.
- `desconectado`: WhatsApp Web carregado, sem QR visível e sem lista de chats.
- `aguardando_qr`: QR presente no DOM; aguardando leitura.
- `conectando`: QR lido; aguardando a lista de conversas.
- `ativo`: lista de conversas presente; leitura liberada.

Nada é inferido: telefone e data de conexão só aparecem se o DOM/armazenamento
do WhatsApp expuser o dado. Caso contrário, ficam `null`.

## 5. Detecção (sem screenshot)

Respeitando o **ADR 0007 — sem screenshot**, a observação é DOM/estado:

```js
// executado no contexto do WhatsApp Web via BiDi
({
  url: location.href,
  pronto: !!document.querySelector('#pane-side, [data-testid="chat-list"]'),
  qr_ref: document.querySelector('[data-ref]')?.getAttribute('data-ref') || null,
  qr_canvas: !!document.querySelector('canvas[aria-label*="QR"], canvas'),
  titulo: document.title
})
```

- `pronto = true` → `ativo`.
- `qr_ref` presente → `aguardando_qr`; o valor é o payload do QR.
- `qr_canvas` sem `data-ref` → fallback: ler `canvas.toDataURL()` via JS
  (continua DOM, não é screenshot) ou o `src` do `<img>` do QR, se existir.
- Nenhum seletor fica espalhado: todos em `whatsapp/session.py`, com fallback
  documentado. O DOM do WhatsApp muda; o módulo isola o risco.

O QR é renderizado **localmente** a partir do payload (`data-ref`) com a lib
`qrcode` (SVG, sem Pillow) e servido como `image/svg+xml`. O payload nunca é
gravado em disco nem em log; guarda-se apenas um hash para detectar rotação.

## 6. Backend

### 6.1 Novo módulo

`python/anota_core/whatsapp/session.py`

- `estado(conn) -> dict`
- `verificar(conn, forcar=False) -> dict`
- `reconectar(conn) -> dict` (single-flight)
- `cancelar(conn) -> dict`
- `qr_svg(conn) -> bytes | None`
- lock de processo + timeout; nunca abre um segundo WebSocket BiDi.

### 6.2 Fila de comandos no BiDi

O `bidi.py` é dono do WebSocket em `run_forever`. Para evitar concorrência:

- adicionar `queue.Queue` de comandos (`status`, `reconnect`, `cancel`);
- o loop BiDi processa e devolve o resultado por `Future`/`Event`;
- a API espera no máximo 10 s e devolve `offline`/`timeout` sem travar;
- `reconnect` navega a aba existente para `https://web.whatsapp.com/` ou cria
  uma nova; não fecha abas do usuário.

### 6.3 Rotas (loopback, `Cache-Control: no-store`)

```text
GET  /api/whatsapp/session
     -> {ok, estado, ativo, desde, telefone, bidi,
         qr: {disponivel, atualizado_em, hash}}

POST /api/whatsapp/session/check
     -> força uma leitura agora

POST /api/whatsapp/session/reconnect
     -> inicia/renova o QR; devolve o estado

GET  /api/whatsapp/session/qr
     -> image/svg+xml; 404 quando não há QR

POST /api/whatsapp/session/cancel
     -> encerra só o fluxo de QR; não derruba sessão ativa
```

Todas as rotas ficam no `web/server.py`, ao lado das demais `/api/whatsapp/*`.
Nenhuma rota é exposta fora de `127.0.0.1`.

### 6.4 Persistência

Chaves em `settings` (SQLite):

| Chave | Conteúdo |
|---|---|
| `wa_session_estado` | `ativo`, `desconectado`, `aguardando_qr`, `conectando`, `offline` |
| `wa_session_desde` | epoch da última confirmação de sessão ativa |
| `wa_session_telefone` | telefone **somente se** o DOM expuser; senão `null` |
| `wa_qr_em` | epoch do QR atual |
| `wa_qr_hash` | SHA-256 do payload (nunca o payload) |
| `wa_ultimo_erro` | mensagem sanitizada (sem payload/QR) |

O QR em si não é persistido. Ao ficar `ativo`, limpar `wa_qr_em`/`wa_qr_hash`.
Eventos de auditoria: `wa_sessao_qr`, `wa_sessao_ativa`, `wa_sessao_offline`
(sem dados sensíveis).

## 7. UI — Configurações → Atendimento

O card segue o spec de UX/UI do turno (`docs/spec/ux-ui-turno.md`) para
linguagem, status, botões e acessibilidade.

Novo card **“Sessão do WhatsApp”**, antes de “Resposta automática”:

- **Status** em pill: `Ativa` (verde), `Aguardando QR` (âmbar),
  `Desconectada` (cinza), `BiDi offline` (vermelho).
- Linha de detalhe: desde quando, telefone (se disponível), último erro.
- **Verificar agora**: força `POST /session/check`.
- **Gerar novo QR**: `POST /session/reconnect`; desabilita enquanto gera.
- **Cancelar**: aparece durante `aguardando_qr`/`conectando`.
- **QR**: `<img src="/api/whatsapp/session/qr?ts=...">` 220×220, instruções
  “WhatsApp → Aparelhos conectados → Conectar um aparelho”.
- Enquanto `aguardando_qr`/`conectando`, polling de 2 s em `/session` e
  renovação da imagem quando o hash mudar.
- Ao ficar `ativo`: para o polling, limpa o QR, mostra “Conectado” e um toast.
- `offline`: explicação “Abra o Firefox pelo atalho do anota.aqui” e botão
  “Tentar de novo”; sem loop agressivo.
- Resposta automática: se `estado !== ativo`, mostrar aviso e não permitir
  ligar o envio automático até conectar (o envio manual assistido continua).

Sem modal bloqueante; o QR fica no próprio card e a tela continua navegável.

## 8. Segurança e limites

- Sem screenshot (ADR 0007); só DOM/estado.
- QR somente em loopback, `no-store`, sem log e sem persistência.
- Nenhum cookie/token de sessão é lido, copiado ou exposto.
- O console continua **sem enviar** WhatsApp sozinho; a sessão só habilita a
  leitura e o envio assistido já existente.
- O QR não é público e expira/rotaciona conforme o WhatsApp.

## 9. Testes e aceite

### Unitários

- `session.estado` a partir de fixtures de DOM (ativo, QR, vazio, offline).
- Extração/validação do `data-ref` (tamanho/prefixo) e fallback de canvas.
- Hash do QR muda quando o payload muda e não vaza o payload.
- Persistência das chaves e limpeza ao ativar.
- Timeout/single-flight: dois `reconnect` simultâneos geram um só pedido.

### Integração

- Fake de WebSocket BiDi: `status`, `reconnect`, `cancel`.
- Rotas: 200/404, `no-store`, QR SVG válido, estados persistidos.
- `GET /api/app`/UI recebem o estado sem quebrar o carregamento atual.

### Manual (com o Firefox do atalho)

1. Sessão logada → `Ativa`; sem QR; leitura de conversas normal.
2. Remover o dispositivo no celular → console detecta `desconectado`.
3. “Gerar novo QR” → QR aparece em até 5 s; escanear → vira `Ativa` sem reload.
4. QR rotaciona sozinho; a imagem acompanha; código antigo não é aceito.
5. Fechar o Firefox → `offline`; reabrir → “Verificar agora” volta a funcionar.
6. Nenhum QR em log, nenhum screenshot, nenhuma aba do usuário fechada.

### Critérios de aceite

- [ ] Estado visível em Configurações sem abrir devtools.
- [ ] Botão de novo QR disponível quando desconectado.
- [ ] QR renderizado localmente e some ao conectar.
- [ ] Reconexão completa sem reiniciar console/Firefox.
- [ ] `offline` tratado com instrução clara, sem travar a UI.
- [ ] Nenhum payload/cookie em log ou banco.
- [ ] Testes unitários e integração verdes.

## 10. Sequência de implementação

1. **Sonda read-only** no DOM atual do WhatsApp Web (BiDi) para confirmar
   seletores `#pane-side`, `[data-ref]`, canvas e o formato do telefone.
   Registrar o resultado neste spec; não alterar código.
2. `whatsapp/session.py` + testes com fixtures.
3. Fila de comandos no `bidi.py` + rotas no `server.py`.
4. Card e polling no `web/app.js`; estado em `/api/app`.
5. Dependência `qrcode>=7.4` em `python/requirements.txt` e no empacotamento.
6. Teste manual completo; atualizar este spec e o `CHANGELOG.md`.

## 11. Riscos e decisões em aberto

| Risco | Mitigação |
|---|---|
| DOM do WhatsApp muda | seletores isolados em `session.py`, fallback canvas, teste com fixture |
| BiDi ocupado/ travado | fila com timeout; nunca segundo WebSocket |
| QR expira durante a leitura | polling de 2 s + hash; renova a imagem |
| Duas instâncias do console | lock de processo + single-flight |
| “Retrato CNPJ” em outro navegador | não copiar cookies; vincular a mesma conta via QR |
| Dependência nova no runtime | `qrcode` é pequeno e puro Python; adicionar ao `requirements.txt` |

**Em aberto:** confirmar qual número/conta deve ser vinculado. O plano assume a
conta do celular do operador; o perfil do “Retrato CNPJ” não é reutilizável
como credencial.
