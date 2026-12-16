# 给 4.2"（ZKC42B-NE4）刷 OpenDisplay 移植固件。
#
# 和备份脚本同样的道理：目标睡着后 SWD 不应答，所以“起监听 → 等 OM26_READY →
# 写固件”整体循环重试，运行期间请你断电重上电。
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File .toolchain\flash_42.ps1
#   可选：-Bin <目录>  -Seconds 600

param(
    [string]$Bin = "D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\board42\i2c0",
    [int]$Seconds = 600,
    [string]$Speed = "1000"
)

$ErrorActionPreference = "Continue"
$repo  = "D:\Seafile\OM6626B\OpenDisplay-OM6626B"
$cfg   = Join-Path $repo "tools\openocd\cmsisdap.cfg"
$hold  = Join-Path $repo "tools\openocd\hold.tcl"
$prof  = Join-Path $repo "tools\openocd\om26-debug-profile.tcl"
$apply = "D:\Seafile\OM6626B\.toolchain\apply-profile-zkc21b.tcl"
$flash = "D:\Seafile\OM6626B\flash_win.py"
$log   = "D:\Seafile\OM6626B\.work\flash42_listener.err.log"

if (-not (Test-Path (Join-Path $Bin "SHA256SUMS"))) { throw "镜像目录无效：$Bin" }

function Start-Listener {
    Get-Process openocd -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
    Remove-Item $log -ErrorAction SilentlyContinue
    $a = @('-f', $cfg, '-f', $hold, '-f', $prof, '-c', 'bindto 127.0.0.1', '-c', 'tcl_port 6666',
           '-c', 'telnet_port disabled', '-c', 'gdb_port disabled', '-c', 'set om26_uart keep',
           '-c', "adapter speed $Speed", '-c', 'init', '-f', $apply)
    $line = ($a | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
    Start-Process -FilePath "openocd" -ArgumentList $line -WorkingDirectory $repo `
        -RedirectStandardOutput "D:\Seafile\OM6626B\.work\flash42_listener.log" `
        -RedirectStandardError $log -WindowStyle Hidden | Out-Null
    for ($i = 0; $i -lt 32; $i++) {
        Start-Sleep -Milliseconds 250
        if (Test-Path $log) {
            $t = Get-Content $log -Raw -ErrorAction SilentlyContinue
            if ($t -match 'OM26_READY') { return $true }
            if ($t -match 'OM26_NOT_READY') { return $false }
        }
    }
    return $false
}

Write-Host ""
Write-Host "  >>> 现在把 4.2"" 板子断电，2 秒后再上电；脚本会持续抢连 <<<" -ForegroundColor Yellow
for ($c = 5; $c -gt 0; $c--) { Write-Host ("      {0}..." -f $c); Start-Sleep -Seconds 1 }
Write-Host ""
Write-Host "== 镜像：$Bin"

$deadline = (Get-Date).AddSeconds($Seconds)
$try = 0
while ((Get-Date) -lt $deadline) {
    $try++
    if (-not (Start-Listener)) {
        Write-Host ("[{0}] 没连上（板子睡着/探针掉线）" -f $try) -ForegroundColor DarkYellow
        Start-Sleep -Milliseconds 400
        continue
    }
    Write-Host ("[{0}] 已连上，写入中…" -f $try) -ForegroundColor Green
    $env:OD_SKIP_BACKUP = "1"
    & python $flash --image-dir $Bin --write --reset
    if ($LASTEXITCODE -eq 0) {
        Write-Host ""
        Write-Host "============================================================"
        Write-Host "  FLASH OK  已写入并复位"
        Write-Host "============================================================"
        exit 0
    }
    Write-Host ("[{0}] 写入失败，重试" -f $try) -ForegroundColor DarkYellow
    Start-Sleep -Milliseconds 600
}

Write-Host "超时未完成。检查：GND 共地 / 板子独立供电 / 换 USB 线。" -ForegroundColor Red
exit 1
