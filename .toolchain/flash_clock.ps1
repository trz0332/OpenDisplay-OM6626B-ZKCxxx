param(
    [string]$ImageDir = "",
    [int]$Tries = 12
)

$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
if (-not $ImageDir) { $ImageDir = Join-Path $repo "ZKC21B_Clock\targets\om6626\build\board21\i2c0" }
$log  = Join-Path $repo ".work\flash_listener.log"
$err  = Join-Path $repo ".work\flash_listener.err.log"
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null

function Start-Listener {
    Get-Process openocd -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 600
    Remove-Item $err -ErrorAction SilentlyContinue
    $openocdArgs = @(
        "-f", "$repo\tools\openocd\cmsisdap.cfg",
        "-f", "$repo\tools\openocd\hold.tcl",
        "-f", "$repo\tools\openocd\om26-debug-profile.tcl",
        "-c", "bindto 127.0.0.1", "-c", "tcl port 6666",
        "-c", "telnet port disabled", "-c", "gdb port disabled",
        "-c", "set om26_uart keep", "-c", "adapter speed 1000", "-c", "init",
        "-f", (Join-Path $repo ".toolchain\apply-profile-zkc21b.tcl")
    )
    $line = ($openocdArgs | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
    Start-Process -FilePath "openocd" -ArgumentList $line -WorkingDirectory $repo `
        -RedirectStandardOutput $log -RedirectStandardError $err -WindowStyle Hidden | Out-Null
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Milliseconds 250
        if (Test-Path $err) {
            if (Select-String -Path $err -Pattern "OM26_READY" -Quiet) { return $true }
            if (Select-String -Path $err -Pattern "OM26_NOT_READY" -Quiet) { return $false }
        }
    }
    return $false
}

for ($attempt = 1; $attempt -le $Tries; $attempt++) {
    Write-Host "[$attempt/$Tries] starting OpenOCD listener ..." -NoNewline
    if (-not (Start-Listener)) {
        Write-Host " failed"
        continue
    }
    Write-Host " ready"

    $env:OD_SKIP_BACKUP = "2"
    Write-Host "        writing image: $ImageDir"
& python (Join-Path $repo "flash_win.py") --image-dir "$ImageDir" --write
    if ($LASTEXITCODE -eq 0) {
        Write-Host "        resetting target ..."
& python (Join-Path $repo ".toolchain\reset_target.py")
        Write-Host ""
        Write-Host "============================================================"
        Write-Host "  FLASH OK - image written and target reset"
        Write-Host "============================================================"
        exit 0
    }
    Write-Host "        write failed, retrying ..."
}

Write-Host ""
Write-Host "FLASH FAILED. Check:"
Write-Host "  1) Pico wired: GP2->SWC, GP3->SWD, GND->GND"
Write-Host "  2) board powered, BOOT not grounded"
Write-Host "  3) if it still fails: hold BOOT to GND, power-cycle, run again"
exit 1
