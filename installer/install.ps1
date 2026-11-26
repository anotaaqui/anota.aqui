#Requires -Version 5.1
<#
.SYNOPSIS
  Instalador do anota.aqui para Windows.

.DESCRIPTION
  Instala e valida o pipeline completo: dependencias (Bun, OpenCode, Firefox
  Developer Edition), build do companion, binarios, native messaging host,
  extensao em perfil dedicado, MCP no OpenCode e skills.

  Nunca instala chave de API, nunca configura impressora e nunca faz login no
  WhatsApp: esses tres passos sao humanos e o verificador aponta o que falta.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File installer\install.ps1 -DryRun

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File installer\install.ps1 -LaunchFirefox

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File installer\install.ps1 -VerifyOnly
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$SkipDependencies,
    [switch]$SkipFirefox,
    [switch]$SkipOpenCode,
    [switch]$SkipExtension,
    [switch]$SkipSkills,
    [switch]$SkipBuild,
    [switch]$LaunchFirefox,
    [switch]$VerifyOnly,
    [switch]$Uninstall,
    [switch]$PurgeData
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version 2.0

#  constantes 
$script:Root       = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$script:CoreSrc    = Join-Path $script:Root "core"
$script:Base       = Join-Path $env:LOCALAPPDATA "anota.aqui"
$script:BinDir     = Join-Path $script:Base "bin"
$script:DataDir    = Join-Path $script:Base "data"
$script:DbPath     = Join-Path $script:DataDir "anota.sqlite"
$script:ProfileDir = Join-Path $script:Base "firefox-profile"
$script:ExtDir     = Join-Path $script:Base "extension"
$script:LogPath    = Join-Path $script:Base "install.log"
$script:HostName   = "anota_aqui"
$script:ExtensionId = "anota-aqui@local"
$script:Results    = New-Object System.Collections.ArrayList
$script:IsAdmin    = $false

#  saida 
function Write-Head([string]$Text) { Write-Host ""; Write-Host "== $Text ==" -ForegroundColor Cyan }
function Write-Ok([string]$Text)   { Write-Host "  ok    $Text" -ForegroundColor Green }
function Write-Warn2([string]$Text){ Write-Host "  warn  $Text" -ForegroundColor Yellow }
function Write-Fail2([string]$Text){ Write-Host "  fail  $Text" -ForegroundColor Red }
function Write-Plan([string]$Text) { Write-Host "  plan  $Text" -ForegroundColor DarkGray }
function Write-Info([string]$Text) { Write-Host "  ..    $Text" -ForegroundColor DarkGray }

function Add-Result([string]$Check, [string]$Status, [string]$Detail) {
    [void]$script:Results.Add([pscustomobject]@{ Check = $Check; Status = $Status; Detail = $Detail })
    switch ($Status) {
        "PASS" { Write-Ok "$Check" }
        "WARN" { Write-Warn2 "$Check - $Detail" }
        "FAIL" { Write-Fail2 "$Check - $Detail" }
        default { Write-Info "$Check - $Detail" }
    }
}

function Test-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Ensure-Dir([string]$Path) {
    if ($DryRun) { Write-Plan "mkdir $Path"; return }
    if (-not (Test-Path -LiteralPath $Path)) {
        New-Item -ItemType Directory -Force -Path $Path | Out-Null
    }
}

function Invoke-Exe {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$ArgList = @(),
        [string]$Cwd,
        [switch]$AllowFail
    )
    $previous = Get-Location
    if ($Cwd) { Set-Location -LiteralPath $Cwd }
    try {
        $output = & $Exe @ArgList 2>&1
        $code = $LASTEXITCODE
    } finally {
        Set-Location -LiteralPath $previous
    }
    if ($code -ne 0 -and -not $AllowFail) {
        $tail = ($output | Select-Object -Last 8 | Out-String).Trim()
        throw "$([IO.Path]::GetFileName($Exe)) saiu com codigo $code`n$tail"
    }
    return [pscustomobject]@{ Code = $code; Output = (($output | Out-String).Trim()) }
}

#  descoberta de ferramentas (PATH pode estar defasado no processo atual) 
function Resolve-Bun {
    $candidates = @()
    $cmd = Get-Command bun -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += $cmd.Source }
    $candidates += (Join-Path $env:USERPROFILE ".bun\bin\bun.exe")

    $packages = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path $packages) {
        $candidates += Get-ChildItem $packages -Directory -Filter "Oven-sh.Bun*" -ErrorAction SilentlyContinue |
            ForEach-Object { Get-ChildItem $_.FullName -Recurse -Filter "bun.exe" -ErrorAction SilentlyContinue |
                Select-Object -ExpandProperty FullName }
    }
    return ($candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1)
}

function Resolve-OpenCode {
    $candidates = @()
    $cmd = Get-Command opencode -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += $cmd.Source }

    $packages = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path $packages) {
        $candidates += Get-ChildItem $packages -Directory -Filter "Anomaly.OpenCode*" -ErrorAction SilentlyContinue |
            ForEach-Object { Get-ChildItem $_.FullName -Recurse -Filter "opencode.exe" -ErrorAction SilentlyContinue |
                Select-Object -ExpandProperty FullName }
    }
    return ($candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1)
}

function Resolve-Firefox {
    $candidates = @(
        (Join-Path $env:ProgramFiles "Firefox Developer Edition\firefox.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Firefox Developer Edition\firefox.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Firefox Developer Edition\firefox.exe")
    )

    $packages = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path $packages) {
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
                if ($props -and $props.DisplayName -like "*Firefox Developer*" -and $props.DisplayIcon) {
                    $candidates += (($props.DisplayIcon -split ",")[0]).Trim('"')
                }
            }
        }
    }

    return ($candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1)
}

function Install-Winget {
    param([string]$Id, [string]$Label)
    if ($DryRun) { Write-Plan "winget install $Id"; return }
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget nao encontrado. Instale $Label manualmente."
    }
    Write-Info "winget install $Id"
    $result = Invoke-Exe -Exe "winget" -ArgList @(
        "install", "--id", $Id, "-e",
        "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"
    ) -AllowFail
    if ($result.Code -ne 0) {
        Write-Warn2 "winget retornou $($result.Code) para $Id (pode ja estar instalado)"
    }
}

#  passos 
function Step-Preflight {
    Write-Head "1/8 pre-checagem"

    $script:IsAdmin = Test-Admin
    $os = [Environment]::OSVersion.Version
    $arch = $env:PROCESSOR_ARCHITECTURE

    Add-Result "Windows 10+" "$(if ($os.Major -ge 10) { 'PASS' } else { 'FAIL' })" "$os"
    Add-Result "arquitetura" "$(if ($arch -match 'AMD64|ARM64') { 'PASS' } else { 'FAIL' })" $arch
    Add-Result "PowerShell 5.1+" "$(if ($PSVersionTable.PSVersion.Major -ge 5) { 'PASS' } else { 'FAIL' })" "$($PSVersionTable.PSVersion)"
    Add-Result "privilegio" "PASS" "$(if ($script:IsAdmin) { 'administrador' } else { 'usuario (HKCU/LOCALAPPDATA)' })"

    if (-not $script:IsAdmin) {
        Write-Info "sem elevacao: instalacao de dependencias de maquina pode exigir admin"
    }

    Ensure-Dir $script:Base
    Ensure-Dir $script:BinDir
    Ensure-Dir $script:DataDir
    Ensure-Dir $script:ExtDir
}

function Step-Dependencies {
    Write-Head "2/8 dependencias"

    if ($SkipDependencies) {
        Add-Result "dependencias" "SKIP" "solicitado -SkipDependencies"
        return
    }

    # Bun (obrigatorio para build)
    $bun = Resolve-Bun
    if (-not $bun) {
        Install-Winget "Oven-sh.Bun" "Bun"
        $bun = Resolve-Bun
    }
    if ($bun) { Add-Result "Bun" "PASS" $bun } else { Add-Result "Bun" "FAIL" "nao encontrado" }

    # OpenCode
    if (-not $SkipOpenCode) {
        $open = Resolve-OpenCode
        if (-not $open) {
            Install-Winget "Anomaly.OpenCode" "OpenCode"
            $open = Resolve-OpenCode
        }
        if ($open) { Add-Result "OpenCode" "PASS" $open } else { Add-Result "OpenCode" "FAIL" "nao encontrado" }
    } else {
        Add-Result "OpenCode" "SKIP" "solicitado -SkipOpenCode"
    }

    # Firefox Developer Edition (aceita extensao sem assinatura)
    if (-not $SkipFirefox) {
        $ff = Resolve-Firefox
        if (-not $ff) {
            if ($DryRun) {
                Write-Plan "winget install Mozilla.Firefox.DeveloperEdition"
            } elseif ($script:IsAdmin) {
                Install-Winget "Mozilla.Firefox.DeveloperEdition" "Firefox Developer Edition"
                $ff = Resolve-Firefox
            } else {
                Add-Result "Firefox Developer Edition" "WARN" "ausente; rode como admin ou instale manualmente (winget install Mozilla.Firefox.DeveloperEdition)"
            }
        }
        if ($ff) { Add-Result "Firefox Developer Edition" "PASS" $ff }
    } else {
        Add-Result "Firefox Developer Edition" "SKIP" "solicitado -SkipFirefox"
    }
}

function Step-Build {
    Write-Head "3/8 build do companion"

    $bun = Resolve-Bun
    if (-not $bun) { Add-Result "build" "FAIL" "Bun ausente"; return }

    $distCore = Join-Path $script:CoreSrc "dist\anota-core.exe"
    $distNative = Join-Path $script:CoreSrc "dist\anota-native.exe"

    if ($SkipBuild) {
        if ((Test-Path $distCore) -and (Test-Path $distNative)) {
            Add-Result "build" "SKIP" "usando dist existente"
        } else {
            Add-Result "build" "FAIL" "-SkipBuild sem binarios em core\dist"
        }
        return
    }

    if ($DryRun) {
        Write-Plan "bun install; check:migrations; check:contracts; bun test; build:exe"
        Add-Result "build" "SKIP" "dry-run"
        return
    }

    $install = Invoke-Exe -Exe $bun -ArgList @("install") -Cwd $script:CoreSrc -AllowFail
    if ($install.Code -ne 0) { Add-Result "bun install" "FAIL" ($install.Output | Select-Object -Last 3 | Out-String); return }
    Add-Result "bun install" "PASS" "dependencias resolvidas"

    foreach ($gate in @("check:migrations", "check:contracts")) {
        $r = Invoke-Exe -Exe $bun -ArgList @("run", $gate) -Cwd $script:CoreSrc -AllowFail
        Add-Result $gate "$(if ($r.Code -eq 0) { 'PASS' } else { 'FAIL' })" "$($r.Output | Select-Object -Last 1)"
    }

    $tests = Invoke-Exe -Exe $bun -ArgList @("test") -Cwd $script:CoreSrc -AllowFail
    $summary = ($tests.Output -split "`n" | Where-Object { $_ -match 'pass|fail' } | Select-Object -Last 2) -join " "
    Add-Result "bun test" "$(if ($tests.Code -eq 0) { 'PASS' } else { 'FAIL' })" $summary

    $build = Invoke-Exe -Exe $bun -ArgList @("run", "build:exe") -Cwd $script:CoreSrc -AllowFail
    Add-Result "build:exe" "$(if ($build.Code -eq 0) { 'PASS' } else { 'FAIL' })" "$($build.Output | Select-Object -Last 1)"
}

function Step-Binaries {
    Write-Head "4/8 binarios e banco"

    $pairs = @(
        @{ Src = Join-Path $script:CoreSrc "dist\anota-core.exe";   Name = "anota-core.exe" },
        @{ Src = Join-Path $script:CoreSrc "dist\anota-native.exe"; Name = "anota-native.exe" },
        @{ Src = Join-Path $script:CoreSrc "dist\SHA256SUMS";       Name = "SHA256SUMS" }
    )

    foreach ($pair in $pairs) {
        if (-not (Test-Path -LiteralPath $pair.Src)) {
            Add-Result "binario $($pair.Name)" "FAIL" "ausente em core\dist"
            continue
        }
        if ($DryRun) {
            Write-Plan "copy $($pair.Src) -> $($script:BinDir)\$($pair.Name)"
        } else {
            Copy-Item -LiteralPath $pair.Src -Destination (Join-Path $script:BinDir $pair.Name) -Force
        }
        Add-Result "binario $($pair.Name)" "PASS" $pair.Src
    }

    if ($DryRun) { Write-Plan "anota-core.exe migrate $($script:DbPath)"; return }

    $coreExe = Join-Path $script:BinDir "anota-core.exe"
    if (Test-Path -LiteralPath $coreExe) {
        $migrate = Invoke-Exe -Exe $coreExe -ArgList @("migrate", $script:DbPath) -AllowFail
        Add-Result "banco inicializado" "$(if ($migrate.Code -eq 0) { 'PASS' } else { 'FAIL' })" $script:DbPath
    }

    # hash dos artefatos copiados
    $sumsPath = Join-Path $script:BinDir "SHA256SUMS"
    if (Test-Path -LiteralPath $sumsPath) {
        $bad = 0
        foreach ($line in Get-Content -LiteralPath $sumsPath) {
            if ($line -match '^([0-9a-fA-F]{64})\s+(.+)$') {
                $expected = $Matches[1].ToLower()
                $name = $Matches[2].Trim()
                $path = Join-Path $script:BinDir $name
                if (-not (Test-Path $path)) { $bad++; continue }
                $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
                if ($actual -ne $expected) { $bad++ }
            }
        }
        Add-Result "hash dos binarios" "$(if ($bad -eq 0) { 'PASS' } else { 'FAIL' })" "$bad divergencia(s)"
    }
}

function Step-NativeHost {
    Write-Head "5/8 native messaging host"

    $nativeExe = Join-Path $script:BinDir "anota-native.exe"
    $manifestDir = Join-Path $env:APPDATA "Mozilla\NativeMessagingHosts"
    $manifestPath = Join-Path $manifestDir "$($script:HostName).json"
    $regPath = "HKCU:\Software\Mozilla\NativeMessagingHosts\$($script:HostName)"

    if (-not (Test-Path -LiteralPath $nativeExe)) {
        Add-Result "native host" "FAIL" "anota-native.exe ausente"
        return
    }

    $manifest = [ordered]@{
        name = $script:HostName
        description = "anota.aqui native host (nunca envia mensagens)"
        path = $nativeExe
        type = "stdio"
        allowed_extensions = @($script:ExtensionId)
    } | ConvertTo-Json -Depth 4

    if ($DryRun) {
        Write-Plan "manifest $manifestPath"
        Write-Plan "registry $regPath"
        Add-Result "native host" "SKIP" "dry-run"
        return
    }

    Ensure-Dir $manifestDir
    Set-Content -LiteralPath $manifestPath -Value $manifest -Encoding UTF8

    New-Item -Path $regPath -Force | Out-Null
    Set-Item -Path $regPath -Value $manifestPath

    $okManifest = (Test-Path -LiteralPath $manifestPath)
    $okReg = (Test-Path $regPath)
    Add-Result "manifesto do host" "$(if ($okManifest) { 'PASS' } else { 'FAIL' })" $manifestPath
    Add-Result "registro do host" "$(if ($okReg) { 'PASS' } else { 'FAIL' })" $regPath
}

function Step-Extension {
    Write-Head "6/8 extensao e perfil"

    if ($SkipExtension) {
        Add-Result "extensao" "SKIP" "solicitado -SkipExtension"
        return
    }

    $extSrc = Join-Path $script:Root "extension"
    $xpi = Join-Path $script:ExtDir "anota-aqui.xpi"

    if ($DryRun) {
        Write-Plan "empacotar $extSrc -> $xpi"
        Write-Plan "perfil dedicado $($script:ProfileDir)"
        Add-Result "extensao" "SKIP" "dry-run"
        return
    }

    Ensure-Dir $script:ExtDir
    if (Test-Path -LiteralPath $xpi) { Remove-Item -LiteralPath $xpi -Force }
    Compress-Archive -Path (Join-Path $extSrc "*") -DestinationPath $xpi -Force

    # valida o manifesto dentro do XPI
    $tmp = Join-Path $env:TEMP ("anota-xpi-" + [Guid]::NewGuid().ToString("N"))
    try {
        Expand-Archive -LiteralPath $xpi -DestinationPath $tmp -Force
        $manifestPath = Join-Path $tmp "manifest.json"
        if (-not (Test-Path $manifestPath)) { throw "manifest.json ausente no XPI" }
        $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json

        Add-Result "XPI empacotado" "PASS" $xpi
        Add-Result "nome do add-on" "$(if ($manifest.name -eq 'anota.aqui') { 'PASS' } else { 'FAIL' })" $manifest.name
        Add-Result "ID do add-on" "$(if ($manifest.browser_specific_settings.gecko.id -eq $script:ExtensionId) { 'PASS' } else { 'FAIL' })" $manifest.browser_specific_settings.gecko.id

        $perms = @($manifest.permissions)
        $expected = @("scripting", "tabs", "storage", "clipboardWrite", "nativeMessaging")
        $missing = @($expected | Where-Object { $perms -notcontains $_ })
        Add-Result "permissoes do add-on" "$(if ($missing.Count -eq 0 -and $perms.Count -eq $expected.Count) { 'PASS' } else { 'FAIL' })" ($perms -join ", ")

        $hosts = @($manifest.host_permissions)
        Add-Result "host unico" "$(if ($hosts.Count -eq 1 -and $hosts[0] -eq 'https://web.whatsapp.com/*') { 'PASS' } else { 'FAIL' })" ($hosts -join ", ")
    } catch {
        Add-Result "XPI" "FAIL" $_.Exception.Message
    } finally {
        if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
    }

    # perfil dedicado
    Ensure-Dir $script:ProfileDir
    Ensure-Dir (Join-Path $script:ProfileDir "extensions")

    $userJs = @'
// anota.aqui - perfil dedicado de automacao.
user_pref("xpinstall.signatures.required", false);
user_pref("extensions.autoDisableScopes", 0);
user_pref("extensions.enabledScopes", 15);
user_pref("app.update.auto", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("toolkit.telemetry.enabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutConfig.showWarning", false);
'@
    Set-Content -LiteralPath (Join-Path $script:ProfileDir "user.js") -Value $userJs -Encoding ASCII

    $installedXpi = Join-Path $script:ProfileDir ("extensions\" + $script:ExtensionId + ".xpi")
    Copy-Item -LiteralPath $xpi -Destination $installedXpi -Force

    Add-Result "perfil dedicado" "PASS" $script:ProfileDir
    Add-Result "extensao no perfil" "PASS" $installedXpi

    if ($LaunchFirefox) {
        $ff = Resolve-Firefox
        if (-not $ff) {
            Add-Result "lancar Firefox" "WARN" "Firefox Developer Edition nao encontrado"
            return
        }
        $argLine = "-profile `"$($script:ProfileDir)`" -no-remote https://web.whatsapp.com"
        Start-Process -FilePath $ff -ArgumentList $argLine | Out-Null
        Write-Info "aguardando o Firefox carregar a extensao..."

        $deadline = (Get-Date).AddSeconds(30)
        $active = $false
        $extJson = Join-Path $script:ProfileDir "extensions.json"
        while ((Get-Date) -lt $deadline) {
            if (Test-Path -LiteralPath $extJson) {
                try {
                    $doc = Get-Content -LiteralPath $extJson -Raw | ConvertFrom-Json
                    $addon = $doc.addons | Where-Object { $_.id -eq $script:ExtensionId } | Select-Object -First 1
                    if ($addon -and $addon.active -eq $true) { $active = $true; break }
                } catch { }
            }
            Start-Sleep -Milliseconds 500
        }
        Add-Result "add-on ativo" "$(if ($active) { 'PASS' } else { 'WARN' })" $(if ($active) { "carregado" } else { "nao confirmado; abra about:debugging" })
    }
}

function Step-OpenCode {
    Write-Head "7/8 OpenCode (MCP e skills)"

    if ($SkipOpenCode) {
        Add-Result "OpenCode" "SKIP" "solicitado -SkipOpenCode"
        return
    }

    $open = Resolve-OpenCode
    $coreExe = Join-Path $script:BinDir "anota-core.exe"
    if (-not $open) { Add-Result "OpenCode" "FAIL" "nao encontrado"; return }
    if (-not (Test-Path -LiteralPath $coreExe)) { Add-Result "MCP" "FAIL" "anota-core.exe ausente"; return }

    if ($DryRun) {
        Write-Plan "opencode mcp add anota --global -- `"$coreExe`" mcp"
        Write-Plan "copiar skills para ~\.config\opencode\skills"
        Add-Result "OpenCode" "SKIP" "dry-run"
        return
    }

    $list = Invoke-Exe -Exe $open -ArgList @("mcp", "list") -AllowFail
    $registered = $list.Output -match "(?m)^\s*[]?\s*anota\b"

    if (-not $registered) {
        $add = Invoke-Exe -Exe $open -ArgList @("mcp", "add", "anota", "--global", "--", $coreExe, "mcp") -AllowFail
        if ($add.Code -ne 0) {
            Write-Warn2 "opencode mcp add falhou: $($add.Output | Select-Object -Last 3)"
        }
        $list = Invoke-Exe -Exe $open -ArgList @("mcp", "list") -AllowFail
        $registered = $list.Output -match "anota"
    }

    Add-Result "MCP registrado" "$(if ($registered) { 'PASS' } else { 'FAIL' })" "servidor anota"

    if (-not $registered) {
        # fallback: so cria config se ainda nao existir (nao sobrescreve jsonc)
        $cfgDir = Join-Path $env:USERPROFILE ".config\opencode"
        $cfgJson = Join-Path $cfgDir "opencode.json"
        $cfgJsonc = Join-Path $cfgDir "opencode.jsonc"
        if (-not (Test-Path $cfgJson) -and -not (Test-Path $cfgJsonc)) {
            Ensure-Dir $cfgDir
            $doc = [ordered]@{
                '$schema' = 'https://opencode.ai/config.json'
                mcp = [ordered]@{
                    servers = [ordered]@{
                        anota = [ordered]@{ type = 'local'; command = @($coreExe, 'mcp') }
                    }
                }
            }
            $doc | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $cfgJson -Encoding UTF8
            Add-Result "config do MCP" "PASS" $cfgJson
        } else {
            Add-Result "config do MCP" "WARN" "config existente; adicione manualmente em mcp.servers"
        }
    }

    # skills
    if (-not $SkipSkills) {
        $src = Join-Path $script:Root "skills"
        $dst = Join-Path $env:USERPROFILE ".config\opencode\skills"
        if (-not (Test-Path $src)) {
            Add-Result "skills" "WARN" "diretorio skills ausente"
        } else {
            Ensure-Dir $dst
            $copied = 0
            Get-ChildItem -LiteralPath $src -Directory | ForEach-Object {
                $target = Join-Path $dst $_.Name
                Ensure-Dir $target
                Copy-Item -Path (Join-Path $_.FullName "*") -Destination $target -Recurse -Force
                $copied++
            }
            Add-Result "skills" "PASS" "$copied skill(s) em $dst"
        }
    } else {
        Add-Result "skills" "SKIP" "solicitado -SkipSkills"
    }

    # credencial do modelo (nao instala)
    $auth = Join-Path $env:USERPROFILE ".config\opencode\auth.json"
    if (Test-Path -LiteralPath $auth) {
        $keys = (Get-Content -LiteralPath $auth -Raw | ConvertFrom-Json).PSObject.Properties.Name
        $hasDeepSeek = $keys -contains "deepseek"
        Add-Result "chave do modelo" "$(if ($hasDeepSeek) { 'PASS' } else { 'WARN' })" $(if ($hasDeepSeek) { "deepseek presente" } else { "rode 'opencode auth login' (deepseek)" })
    } else {
        Add-Result "chave do modelo" "WARN" "auth.json ausente; rode 'opencode auth login'"
    }
}

function Step-Verify {
    Write-Head "8/8 verificacao do pipeline"

    $bun = Resolve-Bun
    $coreExe = Join-Path $script:BinDir "anota-core.exe"
    $nativeExe = Join-Path $script:BinDir "anota-native.exe"

    Add-Result "core instalado" "$(if (Test-Path $coreExe) { 'PASS' } else { 'FAIL' })" $coreExe
    Add-Result "native instalado" "$(if (Test-Path $nativeExe) { 'PASS' } else { 'FAIL' })" $nativeExe

    if ((Test-Path $coreExe) -and -not $DryRun) {
        $version = Invoke-Exe -Exe $coreExe -ArgList @("version") -AllowFail
        Add-Result "core responde" "$(if ($version.Code -eq 0) { 'PASS' } else { 'FAIL' })" "$($version.Output | Select-Object -Last 1)"
    }

    if ($bun -and -not $DryRun) {
        if (Test-Path $coreExe) {
            $mcp = Invoke-Exe -Exe $bun -ArgList @("run", "scripts/smoke-mcp.ts", $coreExe) -Cwd $script:CoreSrc -AllowFail
            Add-Result "MCP ponta a ponta" "$(if ($mcp.Code -eq 0) { 'PASS' } else { 'FAIL' })" "6 tools, sem whatsapp.compose"
        }
        if (Test-Path $nativeExe) {
            $native = Invoke-Exe -Exe $bun -ArgList @("run", "scripts/smoke-native.ts", $nativeExe) -Cwd $script:CoreSrc -AllowFail
            Add-Result "native ponta a ponta" "$(if ($native.Code -eq 0) { 'PASS' } else { 'FAIL' })" "hello + compose.start"
        }
    }

    # extensao
    $xpi = Join-Path $script:ExtDir "anota-aqui.xpi"
    Add-Result "XPI presente" "$(if (Test-Path $xpi) { 'PASS' } else { 'FAIL' })" $xpi
    $profileXpi = Join-Path $script:ProfileDir ("extensions\" + $script:ExtensionId + ".xpi")
    Add-Result "extensao no perfil" "$(if (Test-Path $profileXpi) { 'PASS' } else { 'FAIL' })" $profileXpi

    $userJs = Join-Path $script:ProfileDir "user.js"
    if (Test-Path $userJs) {
        $prefs = Get-Content -LiteralPath $userJs -Raw
        $sig = $prefs -match 'xpinstall\.signatures\.required",\s*false'
        Add-Result "assinatura desativada" "$(if ($sig) { 'PASS' } else { 'FAIL' })" "perfil de desenvolvimento"
    }

    # native host
    $manifestPath = Join-Path $env:APPDATA "Mozilla\NativeMessagingHosts\$($script:HostName).json"
    Add-Result "manifesto do host" "$(if (Test-Path $manifestPath) { 'PASS' } else { 'FAIL' })" $manifestPath
    Add-Result "registro do host" "$(if (Test-Path "HKCU:\Software\Mozilla\NativeMessagingHosts\$($script:HostName)") { 'PASS' } else { 'FAIL' })" "HKCU"

    # opencode
    $open = Resolve-OpenCode
    if ($open) {
        $list = Invoke-Exe -Exe $open -ArgList @("mcp", "list") -AllowFail
        Add-Result "MCP no OpenCode" "$(if ($list.Output -match "anota") { 'PASS' } else { 'FAIL' })" "opencode mcp list"
    } else {
        Add-Result "MCP no OpenCode" "FAIL" "opencode nao encontrado"
    }

    $skillsDst = Join-Path $env:USERPROFILE ".config\opencode\skills"
    if (Test-Path $skillsDst) {
        $skills = Get-ChildItem $skillsDst -Directory | Where-Object { Test-Path (Join-Path $_.FullName "SKILL.md") }
        Add-Result "skills instaladas" "$(if ($skills.Count -ge 5) { 'PASS' } else { 'WARN' })" "$($skills.Count) skill(s)"
    } else {
        Add-Result "skills instaladas" "WARN" "diretorio nao encontrado"
    }

    # itens humanos
    $auth = Join-Path $env:USERPROFILE ".config\opencode\auth.json"
    $hasKey = $false
    if (Test-Path $auth) {
        $keys = (Get-Content $auth -Raw | ConvertFrom-Json).PSObject.Properties.Name
        $hasKey = $keys -contains "deepseek"
    }
    Add-Result "chave DeepSeek" "$(if ($hasKey) { 'PASS' } else { 'WARN' })" $(if ($hasKey) { "presente" } else { "rode: opencode auth login" })

    Add-Result "login no WhatsApp" "WARN" "manual: abra o WhatsApp Web no perfil e leia o QR"
    Add-Result "impressora termica" "WARN" "manual: instale o driver e configure o nome na fase F2"
}

#  relatorio 
function Show-Report {
    Write-Host ""
    Write-Host "===== relatorio =====" -ForegroundColor Cyan
    $script:Results | Format-Table -AutoSize -Property Check, Status, Detail | Out-String -Width 200 | Write-Host

    $fails = @($script:Results | Where-Object { $_.Status -eq "FAIL" })
    $warns = @($script:Results | Where-Object { $_.Status -eq "WARN" })
    Write-Host ("PASS: {0}  WARN: {1}  FAIL: {2}  SKIP: {3}" -f `
        @($script:Results | Where-Object { $_.Status -eq "PASS" }).Count, $warns.Count, $fails.Count, `
        @($script:Results | Where-Object { $_.Status -eq "SKIP" }).Count)

    if ($fails.Count -gt 0) {
        Write-Host ""
        Write-Host "pendencias bloqueantes:" -ForegroundColor Red
        $fails | ForEach-Object { Write-Host "  - $($_.Check): $($_.Detail)" -ForegroundColor Red }
    }

    if ($warns.Count -gt 0) {
        Write-Host ""
        Write-Host "passos humanos:" -ForegroundColor Yellow
        $warns | ForEach-Object { Write-Host "  - $($_.Check): $($_.Detail)" -ForegroundColor Yellow }
    }

    return $fails.Count
}

function Invoke-Uninstall {
    Write-Head "desinstalacao"

    $manifestPath = Join-Path $env:APPDATA "Mozilla\NativeMessagingHosts\$($script:HostName).json"
    $regPath = "HKCU:\Software\Mozilla\NativeMessagingHosts\$($script:HostName)"

    if ($DryRun) {
        Write-Plan "remover $manifestPath"
        Write-Plan "remover $regPath"
        Write-Plan "remover $($script:BinDir), $($script:ExtDir), $($script:ProfileDir)"
        if ($PurgeData) { Write-Plan "remover $($script:DataDir)" }
        return 0
    }

    if (Test-Path $regPath) { Remove-Item $regPath -Recurse -Force; Write-Ok "registro removido" }
    if (Test-Path $manifestPath) { Remove-Item $manifestPath -Force; Write-Ok "manifesto removido" }

    $skillsDst = Join-Path $env:USERPROFILE ".config\opencode\skills"
    if (Test-Path $skillsDst) {
        foreach ($name in @("outbox-triage", "payment-flow", "delivery-status", "customer-onboarding", "whatsapp-dispatch")) {
            $dir = Join-Path $skillsDst $name
            if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
        }
        Write-Ok "skills removidas"
    }

    foreach ($dir in @($script:BinDir, $script:ExtDir, $script:ProfileDir)) {
        if (Test-Path $dir) { Remove-Item $dir -Recurse -Force; Write-Ok "removido $dir" }
    }
    if ($PurgeData -and (Test-Path $script:DataDir)) {
        Remove-Item $script:DataDir -Recurse -Force
        Write-Ok "dados removidos"
    }

    Write-Host ""
    Write-Host "MCP: remova a entrada 'anota' de ~\.config\opencode\opencode.json (mcp.servers)." -ForegroundColor Yellow
    return 0
}

#  main 
function Main {
    Write-Host ""
    Write-Host "anota.aqui - instalador" -ForegroundColor White
    Write-Host "raiz: $($script:Root)" -ForegroundColor DarkGray
    if ($DryRun) { Write-Host "modo: dry-run (nada e gravado)" -ForegroundColor Yellow }

    if (-not (Test-Path $script:Base)) { New-Item -ItemType Directory -Force -Path $script:Base | Out-Null }
    try { Start-Transcript -Path $script:LogPath -Append | Out-Null } catch { }

    try {
        if ($Uninstall) {
            $code = Invoke-Uninstall
            return $code
        }

        $script:IsAdmin = Test-Admin

        if ($VerifyOnly) {
            Step-Verify
            return (Show-Report)
        }

        Step-Preflight
        Step-Dependencies
        Step-Build
        Step-Binaries
        Step-NativeHost
        Step-Extension
        Step-OpenCode
        Step-Verify

        return (Show-Report)
    } finally {
        try { Stop-Transcript | Out-Null } catch { }
    }
}

exit (Main)
