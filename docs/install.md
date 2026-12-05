# Instalação (código público)

O anota.aqui é instalado a partir do repositório público. **Não há mais
instalador/setup.exe**; o empacotamento antigo foi removido em 05/12/2026.

## Pré-requisitos

- Windows 10 ou 11, 64 bits, com PowerShell.
- Python 3.11+ no PATH.
- Firefox (Developer Edition ou padrão, 128+) para o WebDriver BiDi em 9222.
- Git (ou o ZIP do repositório).
- Cerca de 2 GB livres.
- Celular com WhatsApp para o QR.

Instalação das dependências do sistema via `winget` (quando ausentes):

```powershell
winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
winget install --id Mozilla.Firefox -e --accept-source-agreements --accept-package-agreements
winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
```

Se o `winget` não existir, instale Python, Firefox e Git pelos sites oficiais e
volte. Não é preciso administrador para rodar o console; o Python por usuário é
suficiente.

## 1. Clonar o repositório

```powershell
git clone https://github.com/anotaaqui/anota.aqui C:\anota.aqui
cd C:\anota.aqui
```

Sem Git, baixe o ZIP e extraia em `C:\anota.aqui`:

```powershell
Invoke-WebRequest https://github.com/anotaaqui/anota.aqui/archive/refs/heads/main.zip -OutFile $env:TEMP\anota.zip
Expand-Archive $env:TEMP\anota.zip -DestinationPath C:\
Rename-Item C:\anota.aqui-main C:\anota.aqui
cd C:\anota.aqui
```

## 2. Dependências Python

```powershell
python -m pip install -r python\requirements.txt
```

O console usa a biblioteca padrão; o `requirements.txt` instala o
`websocket-client` usado pelo BiDi. Se `python` não for encontrado, feche e abra
o PowerShell de novo depois de instalar o Python.

## 3. Subir o console e o Firefox

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-all.ps1
```

O script:

- sobe o console em `http://127.0.0.1:8790` (ou reutiliza o que já está no ar);
- cria/reutiliza o perfil dedicado em
  `%LOCALAPPDATA%\anota.aqui\firefox-profile`;
- abre o Firefox com `--remote-debugging-port 9222` e as abas do webapp e do
  WhatsApp Web.

Para subir só o console:

```powershell
cd python
python -m anota_core.web.server --port 8790
```

Confirme:

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8790/health -TimeoutSec 5
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:9222/json/version -TimeoutSec 5
```

## 4. Conectar o WhatsApp

Na janela do Firefox dedicado:

1. Abra no celular **WhatsApp → Aparelhos conectados → Conectar um aparelho**.
2. Escaneie o QR.
3. Abra uma conversa de teste; o console lê a conversa aberta via BiDi.

O console **não envia** mensagens sozinho; ele prepara e o humano confirma.

## 5. Configurar o DeepSeek (opcional, recomendado)

1. Compre **US$ 2 ou US$ 5** de crédito em
   <https://platform.deepseek.com/top_up> e crie uma API key.
2. No OpenCode, rode `opencode auth login` e escolha DeepSeek.
3. No console, abra **Ajustes → Triagem e respostas com LLM**, informe a chave,
   salve e clique em **Testar conexão**.
4. A chave fica cifrada com DPAPI no computador; não é devolvida pela API.

Sem chave, a triagem funciona por regras locais.

## 6. Atalhos (opcional)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1
powershell -ExecutionPolicy Bypass -File scripts\install-stop-shortcut.ps1
```

O primeiro cria **anota.aqui** na Área de Trabalho apontando para
`scripts\start-all.ps1`; o segundo cria **Parar anota.aqui**.

## 7. Encerrar

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop-anota.ps1
```

O script encerra o console e as janelas do Firefox do perfil dedicado. Dados,
banco e login do WhatsApp ficam em `%LOCALAPPDATA%\anota.aqui` e são
preservados.

## Atualizar

```powershell
cd C:\anota.aqui
git pull
python -m pip install -r python\requirements.txt
```

Reinicie o console depois de atualizar.

## O que continua manual

1. Login no WhatsApp (QR).
2. Chave do modelo (`opencode auth login` / Ajustes).
3. Driver e nome da impressora térmica.

## Arquivos

| Item | Caminho |
|---|---|
| Repositório clonado | `C:\anota.aqui` |
| Console (log) | `%LOCALAPPDATA%\anota.aqui\logs\console.log` |
| Console (erros) | `%LOCALAPPDATA%\anota.aqui\logs\console.err.log` |
| Banco | `%LOCALAPPDATA%\anota.aqui\data\anota.sqlite` |
| Perfil Firefox | `%LOCALAPPDATA%\anota.aqui\firefox-profile` |
