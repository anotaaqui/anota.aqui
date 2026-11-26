# Leitura do WhatsApp Web

A leitura é feita pelo **companion** via **WebDriver BiDi** do Firefox Developer
Edition. Funciona com a aba do WhatsApp em segundo plano e usa a estrutura atual
do DOM (`data-testid` / `data-id` / `data-pre-plain-text`).

## Fluxo

1. O atalho abre o Firefox com `--remote-debugging-port 9222`.
2. O companion conecta em `ws://127.0.0.1:9222/session` (BiDi), cria uma sessão e
   localiza o contexto cuja URL é `web.whatsapp.com`.
3. A cada 3 s avalia um extrator no contexto da aba e recebe as últimas 80
   mensagens de texto da **conversa aberta**.
4. O resultado entra em `whatsapp_messages`; as regras classificam na hora e o
   worker de LLM refina depois, se estiver ligado.

O extrator identifica a direção por `tail-in` / `tail-out` e, quando não há rabo,
pela posição horizontal da bolha. O `data-id` da mensagem é a chave de deduplicação.

Se o telefone não vier no DOM, o companion reaproveita o cliente real de mesmo
nome e unifica contatos temporários `web:<hash>` antigos, para a mesma conversa
não aparecer em duas partes.

## Por que BiDi

- O DOM do WhatsApp mudou: não existem mais `.message-in` / `.message-out` nem
  `.selectable-text`; as classes são hashes. O seletor por `data-testid` é estável.
- A sessão BiDi é única e não depende do ciclo de vida de um script na página.
- BiDi enxerga a aba mesmo em segundo plano e mantém uma sessão só.

## Requisitos

- Firefox Developer Edition com o perfil dedicado.
- `--remote-debugging-port 9222` (o atalho já inclui).
- `websocket-client` no Python (`python/requirements.txt`).

## Preenchimento do campo

O console não envia mensagens. Quando o atendente aceita uma sugestão, o
companion:

1. localiza a conversa pelo telefone (ou confere o cabeçalho);
2. copia o texto para o clipboard do Windows;
3. foca o campo `[data-testid="conversation-compose-box-input"]` e envia
   **Ctrl+V** via BiDi;
4. para por aí. O atendente revisa e aperta Enter.

O campo é preenchido apenas se estiver vazio. Nenhuma tecla de confirmação é
enviada pelo companion.

## Limites

- Apenas a conversa aberta; a lista inteira não é varrida.
- Só texto; mídia e áudio ficam de fora.
- O telefone pode não estar no cabeçalho; nesse caso o contato usa um identificador
  local (`web:<hash>`).
- O Remote Agent não tem autenticação; escuta só em `127.0.0.1`. Não exponha a porta
  na rede.
