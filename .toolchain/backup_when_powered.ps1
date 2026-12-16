# Wait until the tag is powered (ST-Link target voltage high enough), attach with
# OpenOCD, then perform a read-only full-flash backup with tools/flash.py.
$ErrorActionPreference = 'Continue'
$repo   = Split-Path -Parent $PSScriptRoot
$work   = Join-Path $repo '.work'
$log    = Join-Path $work 'openocd-watch.log'
$errlog = Join-Path $work 'openocd-watch.err.log'
$flash  = Join-Path $repo 'flash_win.py'
$cfg    = Join-Path $repo 'om26-stlink-swd.cfg'
New-Item -ItemType Directory -Force -Path $work | Out-Null

Get-Process openocd -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

$ocdArgs = @(
    '-f', $cfg,
    '-f', 'tools/openocd/hold.tcl',
    '-f', 'tools/openocd/om26-debug-profile.tcl',
    '-c', 'bindto 127.0.0.1',
    '-c', 'tcl port 6666',
    '-c', 'telnet port disabled',
    '-c', 'gdb port disabled',
    '-c', 'set om26_uart keep',
    '-c', 'adapter speed 1000',
    '-c', 'init',
    '-f', 'tools/openocd/apply-profile.tcl'
)
$argLine = ($ocdArgs | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '

$deadline = (Get-Date).AddMinutes(30)
$attempt  = 0
while ((Get-Date) -lt $deadline) {
    $attempt++
    Remove-Item $log, $errlog -Force -ErrorAction SilentlyContinue
    $proc = Start-Process -FilePath 'openocd' -ArgumentList $argLine -WorkingDirectory $repo `
        -RedirectStandardError $errlog -RedirectStandardOutput $log -PassThru -WindowStyle Hidden

    $ready = $false
    for ($i = 0; $i -lt 120; $i++) {
        Start-Sleep -Milliseconds 250
        if ((Test-Path $errlog) -and (Select-String -Path $errlog -Pattern 'OM26_READY' -Quiet)) { $ready = $true; break }
        if ($proc.HasExited) { break }
    }

    if ($ready) {
        Write-Output ("[{0}] OM26_READY on attempt {1}" -f (Get-Date -Format 'HH:mm:ss'), $attempt)
        Write-Output '--- backup output ---'
        & python $flash --backup 2>&1 | ForEach-Object { Write-Output $_ }
        $code = $LASTEXITCODE
        Write-Output ("--- backup exit code: {0} ---" -f $code)
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        exit $code
    }

    $v = 'n/a'
    if (Test-Path $errlog) {
        $m = Select-String -Path $errlog -Pattern 'Target voltage: ([\d.]+)' | Select-Object -Last 1
        if ($m) { $v = $m.Matches[0].Groups[1].Value }
    }
    Write-Output ("[{0}] attempt {1}: not ready, target voltage = {2} V" -f (Get-Date -Format 'HH:mm:ss'), $attempt, $v)
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 4
}

Write-Output 'timeout: target never became ready (30 min)'
exit 2
