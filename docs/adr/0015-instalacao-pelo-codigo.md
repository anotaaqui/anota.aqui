# ADR 0015 — Instalação pelo código, sem instalador

**Status:** aceito (05/12/2026)

## Contexto

O produto tinha um instalador Windows próprio (Inno Setup + PyInstaller) e um
binário de console empacotado. O repositório passou a ser público e o público
inicial (donos de restaurante e agentes OpenCode) consegue clonar e rodar o
console diretamente. O instalador exigia build Windows, hash, manutenção de
atalhos e um artefato separado para cada versão — custo alto para o ganho.

## Decisão

- Remover `installer/` e todo o fluxo de `setup.exe`.
- A instalação oficial é pelo **código público**:
  1. clonar `https://github.com/anotaaqui/anota.aqui`;
  2. Python 3.11+ e `python -m pip install -r python/requirements.txt`;
  3. `scripts/start-all.ps1` para console + Firefox/perfil dedicado/BiDi.
- `scripts/install-shortcut.ps1` e `scripts/stop-anota.ps1` continuam opcionais
  para atalhos e encerramento.
- O roteiro do agente (`INSTALL_AGENT.md`) e a landing ensinam esse fluxo.

## Consequências

- Um artefato e um pipeline de build a menos; instalação auditável pelo código.
- O usuário precisa de Python, Git (ou ZIP) e Firefox; o agente cobre isso.
- Sem setup.exe, sem SHA de instalador e sem atalhos criados automaticamente.
- Dados, banco e login do WhatsApp continuam em `%LOCALAPPDATA%\anota.aqui`.
