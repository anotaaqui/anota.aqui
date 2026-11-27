#Requires -Version 5.1
<#
.SYNOPSIS
  Cria o atalho "Parar anota.aqui" na Area de Trabalho.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$target = Join-Path $root "scripts\stop-anota.ps1"
$icon = Join-Path $root "site\assets\anota.ico"
if (-not (Test-Path -LiteralPath $icon)) {
    $icon = Join-Path $root "python\anota_core\web\favicon.ico"
}

$desktop = [Environment]::GetFolderPath("Desktop")
$path = Join-Path $desktop "Parar anota.aqui.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($path)
$shortcut.TargetPath = (Get-Command powershell.exe).Source
$shortcut.Arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $target + '"'
$shortcut.WorkingDirectory = $root
$shortcut.IconLocation = $icon
$shortcut.Description = "Encerra o console, o core e o Firefox do anota.aqui"
$shortcut.Save()

Write-Host "atalho criado: $path"
