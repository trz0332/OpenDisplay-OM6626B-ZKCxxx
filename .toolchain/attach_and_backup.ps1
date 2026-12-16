# Tight attach loop: try to catch the OM6626B before the stock firmware repurposes
# the SWD pads, then run the read-only full-flash backup.
$ErrorActionPreference = 'Continue'
$repo   = Split-Path -Parent $PSScriptRoot
$work   = Join-Path $repo '.work'
$flash  = Join-Path $repo 'flash_win.py'
$cfg    = Join-Path $repo 'om26-stlink-swd.cfg'
$errlog = Join-Path $work 'attach.err.log'
$outlog = Join-Path $work 'attach.out.log'
New-Item -ItemType Directory -Force -Path $work | Out-Null
Get-Process openocd -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

function Start-Attempt([int]$speed, [int]$waitMs) {
    Remove-Item $errlog, $outlog -Force -ErrorAction SilentlyContinue
    $ocdArgs = @(
        '-f', $cfg,
        '-f', 'tools/openocd/hold.tcl',
        '-f', 'tools/openocd/om26-debug-profile.tcl',
        '-c', 'bindto 127.0.0.1', '-c', 'tcl port 6666',
        '-c', 'telnet port disabled', '-c', 'gdb port disabled',
        '-c', 'set om26_uart keep',
        '-c', "adapter speed $speed",
        '-c', 'init', '-f', 'tools/openocd/apply-profile.tcl'
    )
    $line = ($ocdArgs | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
    $p = Start-Process -FilePath 'openocd' -ArgumentList $line -WorkingDirectory $repo `
        -RedirectStandardError $errlog -RedirectStandardOutput $outlog -PassThru -WindowStyle Hidden
    $deadline = (Get-Date).AddMilliseconds($waitMs)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 100
        if ((Test-Path $errlog) -and (Select-String -Path $errlog -Pattern 'OM26_READY' -Quiet)) { return $p }
        if ($p.HasExited) { return $null }
    }
    if ($p.HasExited) { return $null }
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    return $null
}

$deadline = (Get-Date).AddMinutes(10)
$n = 0
while ((Get-Date) -lt $deadline) {
    $n++
    foreach ($speed in 1000, 100) {
        $proc = Start-Attempt $speed 4000
        if ($proc) {
            Write-Output ("[{0}] OM26_READY at speed {1} after {2} attempts" -f (Get-Date -Format 'HH:mm:ss'), $speed, $n)
            Write-Output '--- backup output ---'
            & python $flash --backup 2>&1 | ForEach-Object { Write-Output $_ }
            $code = $LASTEXITCODE
            Write-Output ("--- backup exit code: {0} ---" -f $code)
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
            exit $code
        }
    }
    if ($n % 10 -eq 0) {
        $v = 'n/a'
        if (Test-Path $errlog) {
            $m = Select-String -Path $errlog -Pattern 'Target voltage: ([\d.]+)' | Select-Object -Last 1
            if ($m) { $v = $m.Matches[0].Groups[1].Value }
        }
        Write-Output ("[{0}] {1} attempts, still no attach (target voltage read as {2} V)" -f (Get-Date -Format 'HH:mm:ss'), $n, $v)
    }
}
Write-Output "timeout after $n attempts"
exit 2
