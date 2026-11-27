#Requires -Version 5.1
<#
.SYNOPSIS
  Gera o instalador Windows do anota.aqui (console + core + Firefox/BiDi).

.DESCRIPTION
  1. congela o console Python com PyInstaller (sem exigir Python no cliente);
  2. compila o instalador com Inno Setup;
  3. calcula o SHA256 do setup e grava SHA256SUMS.txt.

  Requisitos de build: Python + PyInstaller, Inno Setup 6 (iscc no PATH ou em
  %LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe) e o core compilado em
  core\dist\anota-core.exe.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$dist = Join-Path $PSScriptRoot "build\dist"
$setupDir = Join-Path $PSScriptRoot "dist"

$iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
    $candidate = Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"
    if (Test-Path -LiteralPath $candidate) { $iscc = $candidate }
}
if (-not $iscc) { throw "Inno Setup 6 nao encontrado (iscc.exe)." }

if (-not (Test-Path -LiteralPath (Join-Path $root "core\dist\anota-core.exe"))) {
    throw "core\dist\anota-core.exe ausente; rode o build do core antes."
}

Write-Host "== PyInstaller ==" -ForegroundColor Cyan
python -m PyInstaller --noconfirm --clean --onedir --name anota-console `
    --icon "$root\site\assets\anota.ico" `
    --paths "$root\python" `
    --add-data "$root\python\anota_core\web;anota_core\web" `
    --add-data "$root\core\schema;anota_core\schema" `
    --distpath $dist `
    --workpath (Join-Path $PSScriptRoot "build\work") `
    --specpath (Join-Path $PSScriptRoot "build") `
    (Join-Path $PSScriptRoot "console_entry.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }

Write-Host "== Inno Setup ==" -ForegroundColor Cyan
& $iscc (Join-Path $PSScriptRoot "anota.iss")
if ($LASTEXITCODE -ne 0) { throw "ISCC falhou" }

$setup = Get-ChildItem $setupDir -Filter "anota-aqui-setup-*.exe" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
if (-not $setup) { throw "setup nao gerado" }

$hash = (Get-FileHash -LiteralPath $setup.FullName -Algorithm SHA256).Hash.ToLower()
$sums = Join-Path $setupDir "SHA256SUMS.txt"
"$hash  $($setup.Name)" | Set-Content -LiteralPath $sums -Encoding ASCII

Write-Host ""
Write-Host "instalador: $($setup.FullName)" -ForegroundColor Green
Write-Host "tamanho:   $([math]::Round($setup.Length / 1MB, 2)) MB"
Write-Host "sha256:    $hash"
Write-Host "hashes:    $sums"
