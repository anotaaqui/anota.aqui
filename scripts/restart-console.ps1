# anota.aqui - reinicia apenas o console Python, sem fechar o Firefox.
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\restart-console.ps1
#
# O Firefox continua aberto com a aba do WhatsApp Web e o BiDi em 9222.
# O console reconecta ao BiDi ao subir.

[CmdletBinding()]
param(
    [int]$Port = 8790
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$base = Join-Path $env:LOCALAPPDATA "anota.aqui"
$logDir = Join-Path $base "logs"
$serverLog = Join-Path $logDir "console.log"
$serverErr = Join-Path $logDir "console.err.log"

function Write-Step([string]$message) {
    Write-Host ("[anota.aqui] " + $message)
}

function Test-Console {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/health" -UseBasicParsing -TimeoutSec 2
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Resolve-Python {
    $command = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($command) {
        return @{ Exe = $command.Source; Prefix = @() }
    }
    $command = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($command) {
        return @{ Exe = $command.Source; Prefix = @("-3") }
    }
    return $null
}

$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    try {
        Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/shutdown" -Method Post -TimeoutSec 5 | Out-Null
        Write-Step "encerrando console com session.end do BiDi"
    } catch {
        Write-Step "shutdown gracioso indisponivel; encerrando processo"
    }
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Milliseconds 300
        $alive = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        if (-not $alive) { break }
    }
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($listener) {
        $listener | ForEach-Object {
            Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
        }
        Start-Sleep -Seconds 2
    }
    Write-Step "console anterior encerrado"
}

$python = Resolve-Python
if (-not $python) {
    throw "Python 3 nao encontrado."
}

New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$arguments = @($python.Prefix) + @("-m", "anota_core.web.server", "--port", $Port)
$process = Start-Process `
    -FilePath $python.Exe `
    -ArgumentList $arguments `
    -WorkingDirectory (Join-Path $repo "python") `
    -WindowStyle Hidden `
    -RedirectStandardOutput $serverLog `
    -RedirectStandardError $serverErr `
    -PassThru

Write-Step ("console iniciado (pid " + $process.Id + "); Firefox mantido")

for ($attempt = 0; $attempt -lt 60; $attempt++) {
    Start-Sleep -Milliseconds 500
    if (Test-Console) {
        Write-Step "console pronto"
        exit 0
    }
}

throw "O console nao respondeu em 30s. Veja $serverLog"
