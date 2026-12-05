# Instalação

Instalador único para Windows que monta e valida o pipeline inteiro.

## Pré-lançamento (janeiro)

O instalador por usuário (sem admin nem Python) do build `v0.2.0-dev.71` está
pronto, mas **o repositório de código é público agora; o executável público será
publicado em janeiro**. O binário de pré-lançamento é privado e não deve ser
redistribuído.

- Arquivo: `anota-aqui-setup-0.2.0-dev.71.exe` (58,75 MB)
- SHA256: `899eca61a1d2d317f38632b561fa7e2a4462f75a5ffeaaeb6b4019be82052c27`
- Hashes: `SHA256SUMS.txt` no mesmo release privado

## Instalação guiada pelo OpenCode

O caminho público (a partir de janeiro) é a landing:

- Guia: https://anotaaqui.github.io/instalar.html
- Roteiro do agente: https://raw.githubusercontent.com/anotaaqui/anotaaqui.github.io/main/INSTALL_AGENT.md
- Lista de espera: https://github.com/anotaaqui/anotaaqui.github.io/issues/new?template=lista-espera.yml

O agente instala o OpenCode, segue o roteiro, confere o SHA256, instala o
anota.aqui e conduz o QR do WhatsApp e o teste. Antes de janeiro, o roteiro para
no gate de lançamento.

```powershell
Get-FileHash .\anota-aqui-setup-0.2.0-dev.71.exe -Algorithm SHA256
```

O setup instala em `%LOCALAPPDATA%\anota.aqui\app`:

| Item | Destino |
|---|---|
| Console `anota-console.exe` (PyInstaller) | `app\console` |
| Companion `anota-core.exe` | `app\bin` |
| Scripts de iniciar/parar | `app\scripts` |
| Atalhos **anota.aqui**, **Parar anota.aqui** e **anota.aqui (WhatsApp)** | Área de Trabalho e Menu Iniciar |
| Firefox Developer Edition + perfil dedicado com BiDi em 9222 | `%LOCALAPPDATA%\anota.aqui\firefox-profile` |

Dados, banco e login do WhatsApp ficam em `%LOCALAPPDATA%\anota.aqui` e são preservados na desinstalação. O atalho **Parar anota.aqui** encerra console, companion e as janelas do Firefox do perfil dedicado.

Para gerar o setup a partir do código:

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1
```

Requisitos de build: Python + PyInstaller, Inno Setup 6 e `core\dist\anota-core.exe`.

## Uso (a partir do código)

```powershell
# ver o plano sem gravar nada
powershell -ExecutionPolicy Bypass -File installer\install.ps1 -DryRun

# instalar tudo e abrir o Firefox no WhatsApp Web
powershell -ExecutionPolicy Bypass -File installer\install.ps1 -LaunchFirefox

# só verificar
powershell -ExecutionPolicy Bypass -File installer\install.ps1 -VerifyOnly

# desinstalar (mantém dados e o login do WhatsApp)
powershell -ExecutionPolicy Bypass -File installer\uninstall.ps1
```

Flags úteis: `-SkipDependencies`, `-SkipFirefox`, `-SkipOpenCode`, `-SkipSkills`, `-SkipBuild`, `-VerifyOnly`, `-Uninstall`, `-PurgeData`.

## O que ele faz

| Etapa | Ação |
|---|---|
| 1. Pré-checagem | Windows 10+, x64/ARM64, PowerShell 5.1+, detecta privilégio |
| 2. Dependências | instala **Bun**, **OpenCode** e **Firefox Developer Edition** via winget quando ausentes |
| 3. Build | `bun install`, gate de migrações/contratos, testes, `build:exe` |
| 4. Binários | copia `anota-core.exe` para `%LOCALAPPDATA%\anota.aqui\bin`, confere SHA256 e migra o banco |
| 5. Perfil do Firefox | cria o perfil dedicado em `%LOCALAPPDATA%\anota.aqui\firefox-profile`; o atalho abre com `--remote-debugging-port 9222` |
| 6. OpenCode | registra o MCP `anota` e instala as skills em `~/.config/opencode/skills` |
| 7. Verificação | roda o MCP de verdade e valida binário, perfil, config e skills |

## Por que Firefox Developer Edition

O Firefox é o navegador do perfil dedicado e expõe WebDriver BiDi com
`--remote-debugging-port 9222`, que o companion usa para ler a conversa aberta do
WhatsApp. A leitura é feita pela porta BiDi. O perfil dedicado também é a
recomendação de segurança do produto: o agente opera em um perfil sem os seus
logins pessoais.

## O que continua manual

O instalador **não** faz e avisa no relatório:

1. **Chave do modelo** — `opencode auth login` (DeepSeek).
2. **Login no WhatsApp** — abrir o WhatsApp Web no perfil e ler o QR Code.
3. **Impressora térmica** — instalar o driver e informar o nome (fase F2).

## Saída

- Log completo: `%LOCALAPPDATA%\anota.aqui\install.log`
- Binários: `%LOCALAPPDATA%\anota.aqui\bin`
- Banco: `%LOCALAPPDATA%\anota.aqui\data\anota.sqlite`
- Perfil: `%LOCALAPPDATA%\anota.aqui\firefox-profile`

## Atalho de uso diário

Depois da instalação, crie o atalho da Área de Trabalho:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1
```

Ele inicia o console, abre o Firefox no perfil dedicado com BiDi e carrega o
webapp e o WhatsApp Web. Detalhes em [Iniciar tudo](start.md).

## Códigos de saída

- `0` — pipeline completo (pode haver avisos de passos humanos).
- `1` — alguma verificação falhou; veja o relatório.

## Solução de problemas

| Sintoma | Ação |
|---|---|
| winget falha ao instalar Firefox | rode o terminal como administrador |
| `opencode mcp add` falha | o instalador cria a config se ela ainda não existir; senão, adicione `mcp.servers.anota` manualmente |
| leitura não aparece | confirme o Firefox aberto pelo atalho e a porta 9222 em `127.0.0.1` |
| sessão BiDi travada | feche o Firefox e abra de novo pelo atalho; a sessão é encerrada junto |
