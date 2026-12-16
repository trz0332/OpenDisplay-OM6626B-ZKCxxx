# Retry the SWD flash until every sector is written, restarting OpenOCD between
# attempts (the RAM loader sometimes leaves the debug port unresponsive after a
# sector; a fresh session recovers it).
param(
    [Parameter(Mandatory = $true)][string]$ImageDir,
    [int]$MaxTries = 40,
    [int]$Speed = 100
)
$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
$work = Join-Path $repo '.work'
$flash = Join-Path $repo 'flash_win.py'
$cfg = "$repo\tools\openocd\cmsisdap.cfg"
$apply = Join-Path $repo '.toolchain/apply-profile-zkc21b.tcl'
New-Item -ItemType Directory -Force -Path $work | Out-Null

function Start-Listener {
    param([int]$Speed)
    Get-Process openocd -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 600
    $err = Join-Path $work 'retry.err.log'
    $out = Join-Path $work 'retry.out.log'
    Remove-Item $err, $out -Force -ErrorAction SilentlyContinue
    $a = @('-f', $cfg, '-f', 'tools/openocd/hold.tcl', '-f', 'tools/openocd/om26-debug-profile.tcl',
           '-c', 'bindto 127.0.0.1', '-c', 'tcl port 6666', '-c', 'telnet port disabled',
           '-c', 'gdb port disabled', '-c', 'set om26_uart keep', '-c', "adapter speed $Speed",
           '-c', 'init', '-f', $apply)
    $line = ($a | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
    $p = Start-Process -FilePath 'openocd' -ArgumentList $line -WorkingDirectory $repo `
        -RedirectStandardError $err -RedirectStandardOutput $out -PassThru -WindowStyle Hidden
    for ($i = 0; $i -lt 80; $i++) {
        Start-Sleep -Milliseconds 250
        if ((Test-Path $err) -and (Select-String -Path $err -Pattern 'OM26_READY' -Quiet)) { return $p }
        if ($p.HasExited) { return $null }
    }
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    return $null
}

for ($try = 1; $try -le $MaxTries; $try++) {
    $p = Start-Listener -Speed $Speed
    if (-not $p) { Write-Output "[$try] listener failed, retrying"; continue }
    $output = & python $flash --image-dir $ImageDir --write --reset 2>&1
    $code = $LASTEXITCODE
    $output | Select-Object -Last 2 | ForEach-Object { Write-Output "[$try] $_" }
    if ($code -eq 0) {
        Write-Output "[$try] FLASH OK"
        Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        exit 0
    }
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
}
Write-Output 'gave up after retries'
exit 1
