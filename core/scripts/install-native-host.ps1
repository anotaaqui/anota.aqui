param(
    [string]$ExtensionId = "anota-aqui@local",
    [string]$Exe,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"

$hostName = "anota_aqui"
$manifestDir = Join-Path $env:APPDATA "Mozilla\NativeMessagingHosts"
$manifestPath = Join-Path $manifestDir "$hostName.json"
$regPath = "HKCU:\Software\Mozilla\NativeMessagingHosts\$hostName"

if ($Uninstall) {
    if (Test-Path $regPath) { Remove-Item $regPath -Recurse -Force }
    if (Test-Path $manifestPath) { Remove-Item $manifestPath -Force }
    [pscustomobject]@{ mode = "uninstalled"; host = $hostName; manifest = $manifestPath } | ConvertTo-Json
    exit 0
}

if (-not $Exe) {
    $Exe = Join-Path $PSScriptRoot "..\dist\anota-native.exe"
}

$resolved = (Resolve-Path -LiteralPath $Exe -ErrorAction Stop).Path
if (-not (Test-Path -LiteralPath $resolved)) { throw "binario nao encontrado: $Exe" }

$manifest = [ordered]@{
    name               = $hostName
    description        = "anota.aqui native host (nunca envia mensagens)"
    path               = $resolved
    type               = "stdio"
    allowed_extensions = @($ExtensionId)
} | ConvertTo-Json -Depth 4

New-Item -ItemType Directory -Force -Path $manifestDir | Out-Null
Set-Content -LiteralPath $manifestPath -Value $manifest -Encoding UTF8

New-Item -Path $regPath -Force | Out-Null
Set-Item -Path $regPath -Value $manifestPath

[pscustomobject]@{
    mode     = "installed"
    host     = $hostName
    exe      = $resolved
    manifest = $manifestPath
    registry = $regPath
    extension = $ExtensionId
} | ConvertTo-Json
