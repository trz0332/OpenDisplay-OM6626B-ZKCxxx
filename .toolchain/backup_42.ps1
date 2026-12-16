# 整片备份 OM6626B 价签 flash（1 MiB），带"抢连 + 暂停看门狗 + 分块重试"。
#
# 用法（在 D:\Seafile\OM6626B 下）：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .toolchain\backup_42.ps1
#   ... -Out D:\backup\my.bin -Speed 500 -Tries 60
#
# 要点：
#   * 目标休眠后 SWD 会关，只在刚上电的窗口应答，所以脚本反复尝试连接；
#   * 连上后立刻跑 apply-profile（暂停看门狗），否则 dump 到一半会被看门狗复位；
#   * 分 16 块（64 KiB）在同一会话里 dump，单块失败不影响其它块，最后拼起来。

param(
    [string]$Out = "",
    [int]$Tries = 40,
    [string]$Speed = "1000",
    [string]$Cfg = "",
    [int]$Seconds = 240
)

$ErrorActionPreference = "Continue"
$repo  = Split-Path -Parent $PSScriptRoot
if (-not $Out) { $Out = Join-Path $repo "backup\zk42\factory-1MiB.bin" }
$cfg   = if ($Cfg) { $Cfg } else { Join-Path $repo "tools\openocd\cmsisdap.cfg" }
$hold  = Join-Path $repo "tools\openocd\hold.tcl"
$prof  = Join-Path $repo "tools\openocd\om26-debug-profile.tcl"
$apply = Join-Path $repo ".toolchain\apply-profile-zkc21b.tcl"
$base  = 0x400000
$chunk = 0x10000
$count = 16

$dir = Split-Path $Out
$parts = Join-Path $dir "parts42"
New-Item -ItemType Directory -Force $dir, $parts | Out-Null

function Test-Toolchain {
    foreach ($p in @($cfg, $hold, $prof, $apply)) {
        if (-not (Test-Path $p)) { throw "缺少文件：$p" }
    }
    if (-not (Get-Command openocd -ErrorAction SilentlyContinue)) { throw "找不到 openocd（PATH 里没有）" }
}

function Chunk-Ok($i) {
    $f = Join-Path $parts ("chunk-{0:x2}.bin" -f $i)
    return (Test-Path $f) -and ((Get-Item $f).Length -eq $chunk)
}

function Get-Missing {
    $m = @()
    for ($i = 0; $i -lt $count; $i++) { if (-not (Chunk-Ok $i)) { $m += $i } }
    return $m
}

Test-Toolchain
Remove-Item (Join-Path $dir "parts42\*.bin") -ErrorAction SilentlyContinue

Write-Host "== 目标：$Out"
Write-Host "== 每次尝试：连上 → 暂停看门狗 → dump 缺失块"
Write-Host ""
Write-Host "  >>> 现在把板子断电，等 2 秒再上电；脚本会持续抢连 <<<" -ForegroundColor Yellow
for ($c = 5; $c -gt 0; $c--) { Write-Host ("      {0}..." -f $c); Start-Sleep -Seconds 1 }
Write-Host ""

$caught = 0
$deadline = (Get-Date).AddSeconds($Seconds)
$try = 0
$lastError = ""
while ((Get-Date) -lt $deadline) {
    $missing = Get-Missing
    if ($missing.Count -eq 0) { break }
    $try++

    # init → halt → apply-profile（暂停看门狗并校验），然后才开始 dump
    $ocdArgs = @("-f", $cfg, "-f", $hold, "-f", $prof, "-c", "adapter speed $Speed",
                 "-c", "init", "-c", "halt", "-f", $apply)
    foreach ($m in $missing) {
        $addr = [string]::Format("0x{0:x}", [int64]$base + [int64]$m * $chunk)
        $file = (Join-Path $parts ("chunk-{0:x2}.bin" -f $m)) -replace '\\', '/'
        $ocdArgs += @("-c", "catch {dump_image {$file} $addr 0x10000} err; echo CHUNK_$m `$err")
    }
    $ocdArgs += @("-c", "shutdown")

    $ocdOut = & openocd @ocdArgs 2>&1
    $text = (($ocdOut | ForEach-Object { $_.ToString() }) -join "`n")
    $now = (Get-Missing).Count
    $got = $missing.Count - $now

    if ($got -gt 0) {
        $caught++
        Write-Host ("[{0}] 抓到，+{1} 块（剩 {2}）" -f $try, $got, $now) -ForegroundColor Green
    } else {
        if ($text -match 'matching CMSIS-DAP') { $e = '探针不在线 (unable to find a matching CMSIS-DAP device)' }
        elseif ($text -match 'cannot read IDR') { $e = '目标未应答 (cannot read IDR) —— 板子睡着了，请重新上电' }
        elseif ($text -match 'OM26_NOT_READY') { $e = '目标在线但 profile 失败 (OM26_NOT_READY)' }
        elseif ($text -match 'DPIDR') { $e = '连上了，但 dump 没有产出' }
        else { $e = '连接失败（openocd 无有效输出）' }
        if ($e -ne $lastError) {
            $lastError = $e
            Write-Host ("[{0}] {1}" -f $try, $e) -ForegroundColor DarkYellow
        } else {
            Write-Host ("[{0}] 同上" -f $try) -ForegroundColor DarkGray
        }
    }

    Start-Sleep -Milliseconds 800
}

$missing = Get-Missing
if ($missing.Count -ne 0) {
    Write-Host ""
    Write-Host "未完成：还缺 $($missing.Count) 块 -> $($missing -join ', ')"
    Write-Host "已下载的块保留在 $parts，重跑本脚本会接着补。"
    Write-Host "若一直是“探针掉线”：换 USB 线/直插后面板，或改用 ST-Link："
    Write-Host "  换探针：-Cfg $(Join-Path $repo 'om26-stlink-swd.cfg')（或 om26-stlink-srst.cfg）"
    exit 1
}

# 拼接
$fs = [IO.File]::Create($Out)
try {
    for ($i = 0; $i -lt $count; $i++) {
        $bytes = [IO.File]::ReadAllBytes((Join-Path $parts ("chunk-{0:x2}.bin" -f $i)))
        $fs.Write($bytes, 0, $bytes.Length)
    }
} finally { $fs.Close() }

$item = Get-Item $Out
$hash = (Get-FileHash $Out -Algorithm SHA256).Hash
Write-Host ""
Write-Host "== 完成"
Write-Host "   文件：$Out"
Write-Host "   大小：$($item.Length) 字节（期望 1048576）"
Write-Host "   SHA256：$hash"
Write-Host "   抓到的会话数：$caught"
if ($item.Length -ne 1048576) { exit 1 }
