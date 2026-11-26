# anota.aqui - inicia o pipeline local
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\start-all.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\start-all.ps1 -DryRun
#   powershell -ExecutionPolicy Bypass -File scripts\start-all.ps1 -NoBrowser
#
# O que faz:
#   1. sobe o console Python em 127.0.0.1:8790 (se ainda nao estiver no ar)
#   2. abre o Firefox Developer Edition com o perfil dedicado em
#      %LOCALAPPDATA%\anota.aqui\firefox-profile
#   3. abre o webapp e o WhatsApp Web em abas
#
# O Firefox sobe com --remote-debugging-port 9222. O companion usa WebDriver BiDi
# nessa porta para ler a conversa aberta do WhatsApp.

[CmdletBinding()]
param(
    [int]$Port = 8790,
    [switch]$NoBrowser,
    [switch]$NoServer,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$base = Join-Path $env:LOCALAPPDATA "anota.aqui"
$logDir = Join-Path $base "logs"
$serverLog = Join-Path $logDir "console.log"
$serverErr = Join-Path $logDir "console.err.log"
$profileDir = Join-Path $base "firefox-profile"
$consoleUrl = "http://127.0.0.1:$Port/"
$whatsappUrl = "https://web.whatsapp.com"

function Write-Step([string]$message) {
    Write-Host ("[anota.aqui] " + $message)
}

function Show-Message([string]$message, [string]$title, [string]$kind = "Information") {
    try {
        Add-Type -AssemblyName System.Windows.Forms
        $icon = if ($kind -eq "Error") {
            [System.Windows.Forms.MessageBoxIcon]::Error
        } else {
            [System.Windows.Forms.MessageBoxIcon]::Information
        }
        [System.Windows.Forms.MessageBox]::Show(
            $message,
            $title,
            [System.Windows.Forms.MessageBoxButtons]::OK,
            $icon
        ) | Out-Null
    } catch {
        Write-Host $message
    }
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

function Ensure-Profile {
    if (Test-Path $profileDir) {
        return
    }
    if ($DryRun) {
        Write-Step "dry-run: criaria o perfil dedicado em $profileDir"
        return
    }
    New-Item -ItemType Directory -Force -Path $profileDir | Out-Null
    $prefs = @'
// anota.aqui - perfil dedicado para WhatsApp Web e BiDi.
user_pref("app.update.auto", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("toolkit.telemetry.enabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutConfig.showWarning", false);
'@
    Set-Content -LiteralPath (Join-Path $profileDir "user.js") -Value $prefs -Encoding ASCII
    Write-Step "perfil dedicado criado em $profileDir"
}

function Start-Console {
    if ($NoServer) {
        Write-Step "servidor ignorado (-NoServer)"
        return
    }
    if (Test-Console) {
        Write-Step "console ja esta no ar em $consoleUrl"
        return
    }

    $python = Resolve-Python
    if (-not $python) {
        throw "Python 3 nao encontrado. Instale o Python 3.11+ ou rode o instalador."
    }

    if ($DryRun) {
        Write-Step "dry-run: iniciaria $($python.Exe) em python\ na porta $Port"
        return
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

    Write-Step ("console iniciado (pid " + $process.Id + ")")

    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        Start-Sleep -Milliseconds 500
        if (Test-Console) {
            Write-Step "console pronto"
            return
        }
    }
    throw "O console nao respondeu em 20s. Veja $serverLog"
}

function Resolve-Firefox {
    $candidates = @(
        (Join-Path $env:ProgramFiles "Firefox Developer Edition\firefox.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Firefox Developer Edition\firefox.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Firefox Developer Edition\firefox.exe"),
        (Join-Path $env:ProgramFiles "Mozilla Firefox\firefox.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Mozilla Firefox\firefox.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) {
            return $candidate
        }
    }

    $roots = @(
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*",
        "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*",
        "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*"
    )
    foreach ($root in $roots) {
        $entries = Get-ItemProperty $root -ErrorAction SilentlyContinue |
            Where-Object { $_.DisplayName -like "*Firefox*" }
        foreach ($entry in $entries) {
            if ($entry.InstallLocation) {
                $exe = Join-Path $entry.InstallLocation "firefox.exe"
                if (Test-Path $exe) {
                    return $exe
                }
            }
        }
    }
    return $null
}

function Start-Browser {
    if ($NoBrowser) {
        Write-Step "navegador ignorado (-NoBrowser)"
        return
    }

    $bidiActive = Test-NetConnection -ComputerName 127.0.0.1 -Port 9222 -InformationLevel Quiet
    if ($bidiActive) {
        Write-Step "Firefox e BiDi ja ativos; navegador mantido"
        return
    }

    Ensure-Profile

    $firefox = Resolve-Firefox
    if (-not $firefox) {
        Write-Step "Firefox nao encontrado; abrindo no navegador padrao"
        if (-not $DryRun) {
            Start-Process $consoleUrl
            Start-Process $whatsappUrl
        }
        return
    }

    $arguments = if (Test-Path $profileDir) {
        "-profile `"$profileDir`" -no-remote --remote-debugging-port 9222 `"$consoleUrl`" `"$whatsappUrl`""
    } else {
        "--remote-debugging-port 9222 `"$consoleUrl`" `"$whatsappUrl`""
    }

    Write-Step ("Firefox: " + $firefox)
    Write-Step "BiDi: ws://127.0.0.1:9222/session"

    if ($DryRun) {
        Write-Step ("dry-run: " + $firefox + " " + $arguments)
        return
    }

    Start-Process -FilePath $firefox -ArgumentList $arguments
}

try {
    Write-Step "iniciando pipeline"
    Start-Console
    Start-Browser
    if ($DryRun) {
        Write-Step "dry-run concluido"
    }
    exit 0
} catch {
    $message = $_.Exception.Message
    Write-Host ("[anota.aqui] erro: " + $message)
    if (-not $DryRun) {
        Show-Message $message "anota.aqui - falha ao iniciar" "Error"
    }
    exit 1
}
