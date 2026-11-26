param(
    [switch]$DryRun,
    [switch]$PurgeData
)

$installer = Join-Path $PSScriptRoot "install.ps1"
& $installer -Uninstall -DryRun:$DryRun -PurgeData:$PurgeData
exit $LASTEXITCODE
