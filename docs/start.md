# Iniciar tudo

Atalho de uso diário que sobe o pipeline local e abre o navegador no perfil certo.

## Criar o atalho

Uma vez:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1
```

Ele cria **`anota.aqui`** na Área de Trabalho, com o ícone da marca, apontando para
`scripts\start-all.ps1`.

## O que um clique faz

1. **Console** — sobe o servidor Python em `127.0.0.1:8790` se ainda não estiver no ar
   (reutiliza o que já estiver rodando).
2. **Firefox** — abre com o perfil dedicado
   (`%LOCALAPPDATA%\anota.aqui\firefox-profile`) e `--remote-debugging-port 9222`.
3. **Abas** — webapp (`http://127.0.0.1:8790/`) e WhatsApp Web (`https://web.whatsapp.com`).
4. **BiDi** — o companion lê a conversa aberta pela porta 9222; não há processo
   extra.

## Pré-requisitos

- Python 3.11+ disponível no PATH (ou o runtime instalado pelo projeto).
- Rodar **uma vez** o instalador, que cria o Firefox Developer Edition e o perfil
  dedicado:

```powershell
powershell -ExecutionPolicy Bypass -File installer\install.ps1 -LaunchFirefox
```

Sem esse setup, o atalho abre o console e o WhatsApp no Firefox padrão; a leitura
via BiDi não funciona no navegador padrão e o console mostra as conversas já lidas.

## Flags

```powershell
# ver o que seria feito, sem abrir nada
powershell -File scripts\start-all.ps1 -DryRun

# subir só o console
powershell -File scripts\start-all.ps1 -NoBrowser

# abrir só o navegador (console já no ar)
powershell -File scripts\start-all.ps1 -NoServer

# outra porta
powershell -File scripts\start-all.ps1 -Port 8791
```

## Logs e arquivos

| Item | Caminho |
|---|---|
| Log do console | `%LOCALAPPDATA%\anota.aqui\logs\console.log` |
| Erros do console | `%LOCALAPPDATA%\anota.aqui\logs\console.err.log` |
| Perfil do Firefox | `%LOCALAPPDATA%\anota.aqui\firefox-profile` |

## Solução de problemas

| Sintoma | Ação |
|---|---|
| Nada abre | Rode `start.cmd` na raiz para ver a saída; confira o `console.err.log` |
| “console nao respondeu” | Porta 8790 ocupada por outro processo; encerre-o ou use `-Port` |
| Conversas não atualizam | Confirme o Firefox aberto pelo atalho e a porta 9222 em `127.0.0.1` |
| Sessão BiDi travada | Feche todas as janelas do Firefox Developer Edition e abra de novo pelo atalho |
| Atalho quebrou após mover o repositório | Rode `scripts\install-shortcut.ps1` de novo |
