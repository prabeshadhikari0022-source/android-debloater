<#
.SYNOPSIS
    Windows PowerShell helper for android-debloater.
.EXAMPLE
    .\scripts\debloat.ps1 -Action backup
    .\scripts\debloat.ps1 -Action debloat -Preset auto -Tier safe -DryRun
    .\scripts\debloat.ps1 -Action restore -Package com.miui.msa.global
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("doctor", "backup", "debloat", "restore", "animations")]
    [string]$Action,

    [string]$Serial = "",
    [string]$Preset = "auto",
    [ValidateSet("safe", "recommended", "advanced")]
    [string]$Tier = "safe",
    [string]$ListFile = "",
    [string]$Package = "",
    [double]$Scale = 0.5,
    [switch]$DisableOnly,
    [switch]$DryRun,
    [switch]$Yes
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command adb -ErrorAction SilentlyContinue)) {
    Write-Error "adb not found in PATH. Install with: winget install Google.PlatformTools"
}

$RepoRoot = Split-Path -Parent $PSScriptRoot
$AdbPrefix = @()
if ($Serial -ne "") {
    $AdbPrefix = @("-s", $Serial)
}

function Invoke-Adb {
    param([string[]]$ArgsList)
    & adb @AdbPrefix @ArgsList
}

switch ($Action) {
    "doctor" {
        & adb version
        & adb devices -l
    }
    "backup" {
        New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "backups") | Out-Null
        $Stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmss")
        $BackupPath = Join-Path $RepoRoot "backups\packages_backup_${Stamp}.txt"
        $Lines = Invoke-Adb @("shell", "pm", "list", "packages", "-f", "-u")
        $Lines | Out-File -FilePath $BackupPath -Encoding utf8
        Write-Host "[+] Saved package backup to $BackupPath"
    }
    "debloat" {
        if ($ListFile -ne "") {
            if (-not (Test-Path $ListFile)) {
                Write-Error "ListFile not found: $ListFile"
            }
            $Packages = Get-Content $ListFile | ForEach-Object {
                ($_ -split "#")[0].Trim() -replace "^package:", ""
            } | Where-Object { $_ -match "^[A-Za-z0-9_]+(\.[A-Za-z0-9_]+)+$" }

            if ($DryRun) {
                Write-Host "[DRY RUN] Would process $($Packages.Count) package(s):"
                $Packages | ForEach-Object { Write-Host "  - $_" }
                break
            }

            if (-not $Yes) {
                $Confirm = Read-Host "Proceed debloating $($Packages.Count) package(s)? [y/N]"
                if ($Confirm -notin @("y", "Y", "yes", "YES")) {
                    Write-Host "Aborted."
                    break
                }
            }

            foreach ($Pkg in $Packages) {
                if ($DisableOnly) {
                    Invoke-Adb @("shell", "pm", "disable-user", "--user", "0", $Pkg)
                } else {
                    $Out = Invoke-Adb @("shell", "pm", "uninstall", "-k", "--user", "0", $Pkg)
                    if ($Out -match "Success") {
                        Write-Host "[uninstalled] $Pkg"
                    } else {
                        Write-Host "[fallback disable] $Pkg ($Out)"
                        Invoke-Adb @("shell", "pm", "disable-user", "--user", "0", $Pkg)
                    }
                }
            }
        } else {
            $env:PYTHONPATH = Join-Path $RepoRoot "src"
            $PyArgs = @("-m", "android_debloater", "apply", "--preset", $Preset, "--tier", $Tier)
            if ($Serial -ne "") { $PyArgs += @("-s", $Serial) }
            if ($DisableOnly) { $PyArgs += "--disable-only" }
            if ($DryRun) { $PyArgs += "--dry-run" }
            if ($Yes) { $PyArgs += "--yes" }
            & python @PyArgs
        }
    }
    "restore" {
        if ($Package -eq "") {
            Write-Error "Provide -Package <com.example.pkg> to restore."
        }
        if ($Package -notmatch "^[A-Za-z0-9_]+(\.[A-Za-z0-9_]+)+$") {
            Write-Error "Invalid Android package ID: $Package"
        }
        if ($DryRun) {
            Write-Host "[DRY RUN] Would restore: $Package"
            break
        }
        Invoke-Adb @("shell", "cmd", "package", "install-existing", $Package)
        Invoke-Adb @("shell", "pm", "enable", $Package)
    }
    "animations" {
        if ($DryRun) {
            Write-Host "[DRY RUN] Would set animation scales to $Scale"
            break
        }
        Invoke-Adb @("shell", "settings", "put", "global", "window_animation_scale", "$Scale")
        Invoke-Adb @("shell", "settings", "put", "global", "transition_animation_scale", "$Scale")
        Invoke-Adb @("shell", "settings", "put", "global", "animator_duration_scale", "$Scale")
        Write-Host "[+] Animation scales set to $Scale"
    }
}
