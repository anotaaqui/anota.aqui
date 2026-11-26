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
2. **Firefox** — abre com o perfil dedicado do instalador
   (`%LOCALAPPDATA%\anota.aqui\firefox-profile`), onde a extensão `anota-aqui@local` está instalada.
3. **Abas** — webapp (`http://127.0.0.1:8790/`) e WhatsApp Web (`https://web.whatsapp.com`).
4. **Native host** — o Firefox inicia o companion sob demanda; não há processo extra.

## Pré-requisitos

- Python 3.11+ disponível no PATH (ou o runtime instalado pelo projeto).
- Rodar **uma vez** o instalador, que cria o Firefox Developer Edition, o perfil
  dedicado, o XPI e o registro do native host:

```powershell
powershell -ExecutionPolicy Bypass -File installer\install.ps1 -LaunchFirefox
```

Sem esse setup, o atalho abre o console e o WhatsApp no Firefox padrão e mostra um
aviso na primeira execução — a extensão não estará ativa.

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
| Aviso já exibido | `%LOCALAPPDATA%\anota.aqui\.shortcut-warned` |

## Solução de problemas

| Sintoma | Ação |
|---|---|
| Nada abre | Rode `start.cmd` na raiz para ver a saída; confira o `console.err.log` |
| “console nao respondeu” | Porta 8790 ocupada por outro processo; encerre-o ou use `-Port` |
| Extensão não aparece | Rode o instalador; confirme o perfil dedicado e `xpinstall.signatures.required=false` |
| Native host não conecta | Confira `HKCU\Software\Mozilla\NativeMessagingHosts\anota_aqui` |
| Atalho quebrou após mover o repositório | Rode `scripts\install-shortcut.ps1` de novo |
