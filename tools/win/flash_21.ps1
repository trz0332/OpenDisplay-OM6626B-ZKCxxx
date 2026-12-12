# 给 2.13"（ZKC21B-NE4）刷固件：抢 SWD 窗口 -> 写入 -> 复位。
#
# 用法（一般由同目录的 刷机_21.cmd 双击调用）：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .toolchain\flash_21.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File .toolchain\flash_21.ps1 -Bin <镜像目录>
#
# 默认镜像：targets\om6626\build\board21\i2c1（带 NFC 的版本）
#   想刷不带 NFC 的就传 -Bin ...\board21\i2c0
#
# 目标休眠后 SWD 不应答，所以整体循环：起 OpenOCD 监听 -> 等 OM26_READY -> 写入。
# 运行期间按提示给板子断电重上电即可。

param(
    [string]$Bin = "D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\board21\i2c1",
    [int]$Seconds = 600,
    [int]$Speed = 1000,
    [string]$Cfg = ""
)

$ErrorActionPreference = "Continue"

$base  = "D:\Seafile\OM6626B"
$repo  = Join-Path $base "OpenDisplay-OM6626B"
$openocdCfg = if ($Cfg) { $Cfg } else { Join-Path $repo "tools\openocd\cmsisdap.cfg" }
$hold  = Join-Path $repo "tools\openocd\hold.tcl"
$prof  = Join-Path $repo "tools\openocd\om26-debug-profile.tcl"
$apply = Join-Path $base ".toolchain\apply-profile-zkc21b.tcl"
$flash = Join-Path $base "flash_win.py"
$out   = Join-Path $base ".work\flash21_listener.log"
$err   = Join-Path $base ".work\flash21_listener.err.log"

if (-not (Test-Path (Join-Path $Bin "SHA256SUMS"))) {
    Write-Host "镜像目录无效：$Bin" -ForegroundColor Red
    Write-Host "先编译：cd .toolchain; python build_win.py --board 21 --i2c 1" -ForegroundColor Yellow
    exit 2
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  ZKC21B-NE4  flash" -ForegroundColor Cyan
Write-Host "  image: $Bin" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  >>> 现在把 2.13 寸板子断电，2 秒后再上电；脚本会持续抢连 <<<" -ForegroundColor Yellow
for ($c = 5; $c -gt 0; $c--) { Write-Host ("      {0}..." -f $c); Start-Sleep -Seconds 1 }
Write-Host ""

$env:OD_SKIP_BACKUP = "1"
$deadline = (Get-Date).AddSeconds($Seconds)
$try = 0

while ((Get-Date) -lt $deadline) {
    $try++

    Get-Process openocd -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 400
    Remove-Item $err -ErrorAction SilentlyContinue

    $a = @('-f', $openocdCfg, '-f', $hold, '-f', $prof,
           '-c', 'bindto 127.0.0.1', '-c', 'tcl_port 6666',
           '-c', 'telnet_port disabled', '-c', 'gdb_port disabled',
           '-c', 'set om26_uart keep', '-c', "adapter speed $Speed",
           '-c', 'init', '-f', $apply)
    $line = ($a | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
    Start-Process -FilePath "openocd" -ArgumentList $line -WorkingDirectory $repo `
        -RedirectStandardOutput $out -RedirectStandardError $err -WindowStyle Hidden | Out-Null

    $ready = $false
    for ($i = 0; $i -lt 24; $i++) {
        Start-Sleep -Milliseconds 250
        if (Test-Path $err) {
            $t = Get-Content $err -Raw -ErrorAction SilentlyContinue
            if ($t -match 'OM26_READY') { $ready = $true; break }
            if ($t -match 'OM26_NOT_READY') { break }
        }
    }
    if (-not $ready) {
        Write-Host ("[{0}] 没连上（板子睡着 / 探针掉线），重试" -f $try) -ForegroundColor DarkYellow
        Start-Sleep -Milliseconds 350
        continue
    }

    Write-Host ("[{0}] 已连上，写入中…" -f $try) -ForegroundColor Green
    & python $flash --image-dir $Bin --write --reset
    if ($LASTEXITCODE -eq 0) {
        Write-Host ""
        Write-Host "============================================================" -ForegroundColor Green
        Write-Host "  FLASH OK  已写入并复位" -ForegroundColor Green
        Write-Host "  （拔掉 SWD 探针再冷启动一次，NFC 内容才会重写）" -ForegroundColor Green
        Write-Host "============================================================" -ForegroundColor Green
        exit 0
    }
    Write-Host ("[{0}] 写入失败，重试" -f $try) -ForegroundColor DarkYellow
    Start-Sleep -Milliseconds 600
}

Write-Host ""
Write-Host "超时未完成。" -ForegroundColor Red
Write-Host "  1) GP2->SWC  GP3->SWD  GND->GND（共地）" -ForegroundColor Red
Write-Host "  2) 板子独立供电，倒计时内断电重上电" -ForegroundColor Red
Write-Host "  3) 换 USB 线 / 直插后面板" -ForegroundColor Red
exit 1
