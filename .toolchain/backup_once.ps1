# One-shot read-only full-flash backup for the ZKC26B (OM6626B) over ST-Link.
# Starts OpenOCD, waits for OM26_READY, runs tools/flash.py --backup, stops OpenOCD.
param(
    [int]$WaitSeconds = 30,
    [int]$Speed = 1000,
    [string]$Cfg = ''
)
$ErrorActionPreference = 'Continue'
$repo   = Split-Path -Parent $PSScriptRoot
$work   = Join-Path $repo '.work'
$flash  = Join-Path $repo 'flash_win.py'
$cfg    = if ($Cfg) { $Cfg } else { Join-Path $repo 'om26-stlink-swd.cfg' }
$errlog = Join-Path $work 'backup-once.err.log'
$outlog = Join-Path $work 'backup-once.out.log'
New-Item -ItemType Directory -Force -Path $work | Out-Null

Get-Process openocd -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500

$ocdArgs = @(
    '-f', $cfg,
    '-f', 'tools/openocd/hold.tcl',
    '-f', 'tools/openocd/om26-debug-profile.tcl',
    '-c', 'bindto 127.0.0.1',
    '-c', 'tcl port 6666',
    '-c', 'telnet port disabled',
    '-c', 'gdb port disabled',
    '-c', 'set om26_uart keep',
    '-c', "adapter speed $Speed",
    '-c', 'init',
    '-f', 'tools/openocd/apply-profile.tcl'
)
$argLine = ($ocdArgs | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '

Write-Host "启动 OpenOCD（$Speed kHz），最多等待 $WaitSeconds 秒 …"
Remove-Item $errlog, $outlog -Force -ErrorAction SilentlyContinue
$proc = Start-Process -FilePath 'openocd' -ArgumentList $argLine -WorkingDirectory $repo `
    -RedirectStandardError $errlog -RedirectStandardOutput $outlog -PassThru -WindowStyle Hidden

$ready = $false
$deadline = (Get-Date).AddSeconds($WaitSeconds)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 300
    if ((Test-Path $errlog) -and (Select-String -Path $errlog -Pattern 'OM26_READY' -Quiet)) { $ready = $true; break }
    if ($proc.HasExited) { break }
}

if (-not $ready) {
    Write-Host ''
    Write-Host '没能连上目标（内核没有进入 SWD 调试状态）。OpenOCD 最后几行：' -ForegroundColor Yellow
    if (Test-Path $errlog) {
        Get-Content $errlog -Tail 8 | ForEach-Object { Write-Host "  $_" }
    }
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    Write-Host ''
    Write-Host '排查顺序：' -ForegroundColor Cyan
    Write-Host '  1) 确认 BOOT 焊盘在“上电前”就接到 GND，并且一直保持低电平'
    Write-Host '  2) 拔掉 ST-Link USB 再插回，让板子重新上电'
    Write-Host '  3) 如果 ST-Link 的 VCC 没给板子供电，用电池或外部 3.3V'
    Write-Host '  4) 仍报 status 0x5 → 调试口可能被锁，只能走 UART ISP'
    exit 2
}

Write-Host 'OM26_READY：已 halt 内核并暂停看门狗，开始只读备份 …' -ForegroundColor Green
& python $flash --backup 2>&1 | ForEach-Object { Write-Host $_ }
$code = $LASTEXITCODE
Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue

$dir = Get-ChildItem (Join-Path $work 'swd-*') -Directory -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($dir) {
    $bin = Join-Path $dir.FullName 'before-flash.bin'
    if (Test-Path $bin) {
        $len = (Get-Item $bin).Length
        $sha = (Get-FileHash $bin -Algorithm SHA256).Hash.ToLower()
        Write-Host ''
        Write-Host '=== 备份完成 ===' -ForegroundColor Green
        Write-Host "目录 : $($dir.FullName)"
        Write-Host "文件 : before-flash.bin  ($len bytes)"
        Write-Host "SHA256: $sha"
        if ($len -eq 1048576) { Write-Host '大小 1 MiB 正确（整片 flash）' -ForegroundColor Green }
        else { Write-Host "警告：大小不是 1 MiB，可能不完整" -ForegroundColor Yellow }
    }
}
Write-Host ''
Write-Host "flash.py 退出码: $code"
exit $code
