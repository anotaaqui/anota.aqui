#Requires -Version 5.1
<#
.SYNOPSIS
  Encerra todos os processos do anota.aqui neste computador.

.DESCRIPTION
  Fecha o console (porta 8790), o companion (anota-core.exe / anota-console.exe)
  e as janelas do Firefox abertas com o perfil dedicado do anota.aqui. Nao mexe
  no seu Firefox pessoal nem em outros programas.

  A acao e registrada em %LOCALAPPDATA%\anota.aqui\logs\stop.log.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "SilentlyContinue"
$base = Join-Path $env:LOCALAPPDATA "anota.aqui"
$logDir = Join-Path $base "logs"
$logPath = Join-Path $logDir "stop.log"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

function Write-Log([string]$message) {
    $line = "{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $message
    Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
}

Write-Log "pedido de encerramento"

# 1. desligamento educado do console
try {
    Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8790/api/shutdown" -TimeoutSec 3 | Out-Null
    Write-Log "console respondeu ao /api/shutdown"
} catch {
    Write-Log "console nao respondeu (talvez ja esteja fechado)"
}
Start-Sleep -Milliseconds 900

# 2. processos do console, companion e Firefox dedicado
$targets = Get-CimInstance Win32_Process | Where-Object {
    $name = $_.Name
    $cmd = $_.CommandLine
    if (-not $cmd) { return $false }
    if ($name -match '^(python|python3|py)\.exe$' -and $cmd -match 'anota_core\.web\.server|anota\.aqui') { return $true }
    if ($name -eq 'anota-core.exe' -or $name -eq 'anota-console.exe') { return $true }
    if ($name -eq 'bun.exe' -and $cmd -match 'anota-core|mcp/server\.ts') { return $true }
    if ($name -eq 'firefox.exe' -and ($cmd -match 'anota\.aqui\\firefox(-demo)?-profile' -or $cmd -match '--remote-debugging-port\s+922[23]')) { return $true }
    return $false
}

foreach ($process in $targets) {
    Write-Log ("encerrando {0} (pid {1})" -f $process.Name, $process.ProcessId)
    Stop-Process -Id $process.ProcessId -Force
}

# 3. qualquer coisa ainda ouvindo na 8790
$listeners = Get-NetTCPConnection -LocalPort 8790 -State Listen -ErrorAction SilentlyContinue
foreach ($listener in $listeners) {
    $owner = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
    if ($owner) {
        Write-Log ("encerrando dono da porta 8790: {0} (pid {1})" -f $owner.ProcessName, $owner.Id)
        Stop-Process -Id $owner.Id -Force
    }
}

Start-Sleep -Milliseconds 500
$remaining = @(Get-CimInstance Win32_Process | Where-Object {
    $_.Name -eq 'anota-core.exe' -or $_.Name -eq 'anota-console.exe' -or
    ($_.Name -match '^python' -and $_.CommandLine -match 'anota_core\.web\.server')
})
if ($remaining.Count -eq 0) {
    Write-Log "tudo encerrado"
} else {
    Write-Log ("restaram {0} processo(s)" -f $remaining.Count)
}
