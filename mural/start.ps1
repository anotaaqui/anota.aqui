#Requires -Version 5.1
<#
.SYNOPSIS
  Sobe o mural de agradecimentos em 127.0.0.1:8791, se ainda não estiver no ar.

.DESCRIPTION
  Processo separado do console. Lê o DSN de ANOTA_MURAL_DSN ou de
  %LOCALAPPDATA%\anota.aqui\mural.env. Não mexe no console, no Firefox nem no
  WhatsApp.
#>
[CmdletBinding()]
param(
    [int]$Port = 8791
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$base = Join-Path $env:LOCALAPPDATA "anota.aqui"
$logs = Join-Path $base "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$ouvindo = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($ouvindo) {
    Write-Host "mural ja esta no ar em http://127.0.0.1:$Port/"
    exit 0
}

if (-not $env:ANOTA_MURAL_DSN) {
    $envFile = Join-Path $base "mural.env"
    if (Test-Path -LiteralPath $envFile) {
        Get-Content -LiteralPath $envFile | ForEach-Object {
            if ($_ -match '^\s*ANOTA_MURAL_DSN\s*=\s*(.+)$') {
                $env:ANOTA_MURAL_DSN = $matches[1].Trim().Trim('"').Trim("'")
            }
        }
    }
}
if (-not $env:ANOTA_MURAL_DSN) {
    Write-Warning "ANOTA_MURAL_DSN nao configurado: a pagina abre, mas o POST responde 503."
}

$python = $env:ANOTA_MURAL_PYTHON
if (-not $python) {
    $python = Join-Path $env:LOCALAPPDATA "anota.aqui\app\python\python.exe"
}
if (-not (Test-Path -LiteralPath $python)) {
    $venv = Join-Path $env:USERPROFILE "social-tracker\.venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $venv) {
        $python = $venv
    }
}
if (-not (Test-Path -LiteralPath $python)) {
    $python = (Get-Command python -ErrorAction SilentlyContinue).Source
}
if (-not $python) {
    throw "python nao encontrado"
}

$saida = Join-Path $logs "mural.log"
$erro = Join-Path $logs "mural.err.log"
Start-Process -FilePath $python `
    -ArgumentList @("-m", "mural.server", "--port", "$Port") `
    -WorkingDirectory $raiz `
    -RedirectStandardOutput $saida `
    -RedirectStandardError $erro `
    -WindowStyle Hidden

for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 400
    try {
        Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 1 | Out-Null
        Write-Host "mural no ar em http://127.0.0.1:$Port/"
        exit 0
    } catch { }
}
Write-Warning "mural nao respondeu; veja $erro"
exit 1
