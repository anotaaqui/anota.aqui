# ADR 0003 — Native messaging como transporte primário

**Status:** aceito

## Contexto

O plugin de referência usava WebSocket em `127.0.0.1` com token. A auditoria mostrou que o servidor não validava `Origin` nem `Host`, permitia conexão de qualquer página, logava o token em claro e não limitava `maxPayload`.

## Decisão

O canal primário entre extensão e core é **native messaging**. WebSocket loopback permanece apenas para clientes que não são o navegador (OpenCode, MCP), com validação de `Origin`, `Host`, token e limite de payload.

## Consequências

- Não há porta escutando para a extensão: elimina a classe de ataque de origem/rebinding.
- O host nativo precisa ser instalado por máquina (`%APPDATA%\Mozilla\NativeMessagingHosts`), com `allowed_extensions`.
- Limite de ~1 MB por mensagem: mídia trafega por caminho local, nunca base64.
- Event page pode ser descarregado: o core é a fonte da verdade e a reconexão é trivial.
