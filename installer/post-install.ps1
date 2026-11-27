#Requires -Version 5.1
<#
.SYNOPSIS
  Pos-instalacao do anota.aqui: Firefox Developer Edition, perfil BiDi e atalho.

.DESCRIPTION
  Garante o Firefox Developer Edition (winget quando ausente), cria o perfil
  dedicado com as preferencias de BiDi e o atalho "anota.aqui (WhatsApp)" que
  abre o WhatsApp Web e o console na porta 9222.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "SilentlyContinue"
$base = Join-Path $env:LOCALAPPDATA "anota.aqui"
$profile = Join-Path $base "firefox-profile"
$logDir = Join-Path $base "logs"
$logPath = Join-Path $logDir "install.log"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

function Write-Log([string]$message) {
    "{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $message |
        Add-Content -LiteralPath $logPath -Encoding UTF8
}

function Resolve-Firefox {
    $candidates = @(
        (Join-Path $env:ProgramFiles "Firefox Developer Edition\firefox.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Firefox Developer Edition\firefox.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Firefox Developer Edition\firefox.exe")
    )
    $packages = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path -LiteralPath $packages) {
        $candidates += Get-ChildItem $packages -Directory -Filter "Mozilla.Firefox.DeveloperEdition*" -ErrorAction SilentlyContinue |
            ForEach-Object { Get-ChildItem $_.FullName -Recurse -Filter "firefox.exe" -ErrorAction SilentlyContinue |
                Select-Object -ExpandProperty FullName }
    }
    foreach ($hive in @(
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    )) {
        if (Test-Path $hive) {
            Get-ChildItem $hive -ErrorAction SilentlyContinue | ForEach-Object {
                $props = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
                if ($props) {
                    $display = $props.PSObject.Properties['DisplayName']
                    $icon = $props.PSObject.Properties['DisplayIcon']
                    if ($display -and $icon -and $display.Value -like "*Firefox Developer*") {
                        $candidates += (($icon.Value -split ",")[0]).Trim('"')
                    }
                }
            }
        }
    }
    return ($candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1)
}

$firefox = Resolve-Firefox
if (-not $firefox -and (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
    Write-Log "Firefox Developer Edition ausente; winget (timeout 180s)"
    $arguments = @(
        "install", "--id", "Mozilla.Firefox.DeveloperEdition", "-e",
        "--scope", "user", "--silent",
        "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"
    )
    $process = Start-Process -FilePath "winget.exe" -ArgumentList $arguments -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logDir "winget.out.log") `
        -RedirectStandardError (Join-Path $logDir "winget.err.log") -PassThru
    if (-not $process.WaitForExit(180000)) {
        Write-Log "winget nao terminou em 180s; encerrando"
        try { $process.Kill() } catch { }
    } else {
        Write-Log "winget terminou com codigo $($process.ExitCode)"
    }
    $firefox = Resolve-Firefox
}

New-Item -ItemType Directory -Force -Path $profile | Out-Null
@'
// anota.aqui - perfil dedicado para WhatsApp Web e BiDi.
user_pref("app.update.auto", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("toolkit.telemetry.enabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutConfig.showWarning", false);
'@ | Set-Content -LiteralPath (Join-Path $profile "user.js") -Encoding ASCII
Write-Log "perfil dedicado: $profile"

if ($firefox) {
    Write-Log "Firefox: $firefox"
    $shell = New-Object -ComObject WScript.Shell
    foreach ($dir in @(
        [Environment]::GetFolderPath("Desktop"),
        (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\anota.aqui")
    )) {
        if (-not (Test-Path -LiteralPath $dir)) { continue }
        $path = Join-Path $dir "anota.aqui (WhatsApp).lnk"
        $shortcut = $shell.CreateShortcut($path)
        $shortcut.TargetPath = $firefox
        $shortcut.Arguments = '-profile "' + $profile + '" -no-remote --remote-debugging-port 9222 http://127.0.0.1:8790/ https://web.whatsapp.com'
        $shortcut.WorkingDirectory = Split-Path -Parent $firefox
        $shortcut.Description = "WhatsApp Web e console no perfil dedicado, com BiDi em 9222"
        $shortcut.Save()
    }
    Write-Log "atalho do Firefox criado"
} else {
    Write-Log "Firefox Developer Edition nao encontrado; instale com: winget install Mozilla.Firefox.DeveloperEdition"
}
