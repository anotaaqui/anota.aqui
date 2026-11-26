# anota.aqui - cria o atalho na area de trabalho
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\install-shortcut.ps1

[CmdletBinding()]
param(
    [string]$Name = "anota.aqui"
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$launcher = Join-Path $repo "scripts\start-all.ps1"
$icon = Join-Path $repo "site\assets\anota.ico"
$iconScript = Join-Path $repo "scripts\make-icon.py"

if (-not (Test-Path $launcher)) {
    throw "Launcher nao encontrado: $launcher"
}

if (-not (Test-Path $icon)) {
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $python) {
        $python = Get-Command py.exe -ErrorAction SilentlyContinue
    }
    if ($python) {
        & $python.Source $iconScript | Out-Null
    }
}

$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop ($Name + ".lnk")
$powershell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $powershell
$shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$launcher`""
$shortcut.WorkingDirectory = $repo
$shortcut.Description = "Inicia o console, o Firefox com a extensao e o WhatsApp Web"
if (Test-Path $icon) {
    $shortcut.IconLocation = "$icon,0"
}
$shortcut.Save()

Write-Host ("atalho criado: " + $shortcutPath)
Write-Host ("destino: " + $launcher)
