# Instalação

Instalador único para Windows que monta e valida o pipeline inteiro.

## Uso

```powershell
# ver o plano sem gravar nada
powershell -ExecutionPolicy Bypass -File installer\install.ps1 -DryRun

# instalar tudo e abrir o Firefox no WhatsApp Web
powershell -ExecutionPolicy Bypass -File installer\install.ps1 -LaunchFirefox

# só verificar
powershell -ExecutionPolicy Bypass -File installer\install.ps1 -VerifyOnly

# desinstalar (mantém dados)
powershell -ExecutionPolicy Bypass -File installer\uninstall.ps1
```

Flags úteis: `-SkipDependencies`, `-SkipFirefox`, `-SkipOpenCode`, `-SkipExtension`, `-SkipSkills`, `-SkipBuild`, `-VerifyOnly`, `-Uninstall`, `-PurgeData`.

## O que ele faz

| Etapa | Ação |
|---|---|
| 1. Pré-checagem | Windows 10+, x64/ARM64, PowerShell 5.1+, detecta privilégio |
| 2. Dependências | instala **Bun**, **OpenCode** e **Firefox Developer Edition** via winget quando ausentes |
| 3. Build | `bun install`, gate de migrações/contratos, 48 testes, `build:exe` |
| 4. Binários | copia `anota-core.exe` e `anota-native.exe` para `%LOCALAPPDATA%\anota.aqui\bin`, confere SHA256 e migra o banco |
| 5. Native host | manifesto + registro HKCU para o Firefox falar com o companion sem porta |
| 6. Extensão | empacota o XPI, cria perfil dedicado, desliga exigência de assinatura, instala o add-on |
| 7. OpenCode | registra o MCP `anota` e instala as skills em `~/.config/opencode/skills` |
| 8. Verificação | roda MCP e native messaging de verdade, valida XPI, registro, config e skills |

## Por que Firefox Developer Edition

Firefox comum (release) não carrega extensão sem assinatura. O instalador usa **Developer Edition** com um **perfil dedicado** e `xpinstall.signatures.required=false`, sem tocar no seu Firefox do dia a dia. É também a recomendação de segurança do produto: o agente deve operar em um perfil sem os seus logins pessoais.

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
- XPI: `%LOCALAPPDATA%\anota.aqui\extension\anota-aqui.xpi`

## Atalho de uso diário

Depois da instalação, crie o atalho da Área de Trabalho:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1
```

Ele inicia o console, abre o Firefox no perfil dedicado com a extensão e carrega o
webapp e o WhatsApp Web. Detalhes em [Iniciar tudo](start.md).

## Códigos de saída

- `0` — pipeline completo (pode haver avisos de passos humanos).
- `1` — alguma verificação falhou; veja o relatório.

## Solução de problemas

| Sintoma | Ação |
|---|---|
| winget falha ao instalar Firefox | rode o terminal como administrador |
| `opencode mcp add` falha | o instalador cria a config se ela ainda não existir; senão, adicione `mcp.servers.anota` manualmente |
| add-on não ativa | confirme o perfil dedicado e `xpinstall.signatures.required=false` em `about:config` |
| native host não conecta | confira o registro `HKCU\Software\Mozilla\NativeMessagingHosts\anota_aqui` e o caminho em `%APPDATA%\Mozilla\NativeMessagingHosts\anota_aqui.json` |
