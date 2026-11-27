#Requires -Version 5.1
<#
.SYNOPSIS
  Abre o console instalado e o Firefox dedicado com BiDi.

.DESCRIPTION
  Sobe o anota-console.exe na porta 8790 se ainda nao estiver no ar, abre o
  Firefox Developer Edition no perfil dedicado com --remote-debugging-port 9222
  e carrega o console e o WhatsApp Web. Se o Firefox nao estiver instalado,
  abre o console no navegador padrao.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "SilentlyContinue"
$appDir = Split-Path -Parent $PSScriptRoot
$base = Join-Path $env:LOCALAPPDATA "anota.aqui"
$console = Join-Path $appDir "console\anota-console.exe"
$db = Join-Path $base "anota.sqlite"
$profile = Join-Path $base "firefox-profile"
$port = 8790
$url = "http://127.0.0.1:$port/"
$logDir = Join-Path $base "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

function Write-Log([string]$message) {
    "{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $message |
        Add-Content -LiteralPath (Join-Path $logDir "start.log") -Encoding UTF8
}

$listening = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if (-not $listening -and (Test-Path -LiteralPath $console)) {
    Write-Log "subindo console em $port"
    Start-Process -FilePath $console -ArgumentList @("--port", "$port", "--db", $db) -WindowStyle Hidden
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            Invoke-WebRequest -Uri ($url + "health") -UseBasicParsing -TimeoutSec 1 | Out-Null
            break
        } catch { }
    }
} else {
    Write-Log "console ja estava no ar"
}

$firefox = @(
    (Join-Path $env:ProgramFiles "Firefox Developer Edition\firefox.exe"),
    (Join-Path ${env:ProgramFiles(x86)} "Firefox Developer Edition\firefox.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Firefox Developer Edition\firefox.exe")
) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1

if ($firefox) {
    if (-not (Test-Path -LiteralPath $profile)) {
        New-Item -ItemType Directory -Force -Path $profile | Out-Null
        @'
user_pref("app.update.auto", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("toolkit.telemetry.enabled", false);
'@ | Set-Content -LiteralPath (Join-Path $profile "user.js") -Encoding ASCII
    }
    Write-Log "abrindo Firefox com BiDi em 9222"
    $arguments = @(
        "-profile", $profile,
        "-no-remote",
        "--remote-debugging-port", "9222",
        $url,
        "https://web.whatsapp.com"
    )
    Start-Process -FilePath $firefox -ArgumentList $arguments
} else {
    Write-Log "Firefox Developer Edition ausente; abrindo o console no navegador padrao"
    Start-Process $url
}
