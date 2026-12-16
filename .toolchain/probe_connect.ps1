# 探测 OM6626B 是否能被 SWD 探针连上（只读：init + halt + 读 CPUID/板型，不写 Flash）
# 默认使用 Pico debugprobe（CMSIS-DAP）；也支持 ST-Link（传入 -Cfg）。
param(
    [string]$Cfg = '',
    [int[]]$Speeds = @(1000, 400, 100, 50, 10)
)
$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
$work = Join-Path $repo '.work'
if (-not $Cfg) { $Cfg = Join-Path $repo 'tools\openocd\cmsisdap.cfg' }
New-Item -ItemType Directory -Force -Path $work | Out-Null

function Write-Head($text) { Write-Host ''; Write-Host "== $text ==" -ForegroundColor Cyan }

# ---------- 1. 探针是否在线 ----------
Write-Head '探针检查'
$cfgLeaf = Split-Path $Cfg -Leaf
if ($cfgLeaf -match 'cmsisdap') {
    $n = (Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
          Where-Object { $_.InstanceId -match 'VID_2E8A&PID_000C&MI_00' } | Measure-Object).Count
    if ($n -gt 0) { Write-Host '  Pico debugprobe: 在线 (CMSIS-DAP v2)' -ForegroundColor Green }
    else { Write-Host '  Pico debugprobe: 未找到！请插好 Pico（应显示 CMSIS-DAP v2 Interface）' -ForegroundColor Red; exit 2 }
} else {
    $n = (Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
          Where-Object { $_.InstanceId -match 'VID_0483' } | Measure-Object).Count
    if ($n -gt 0) { Write-Host "  ST-Link: 在线 ($n 个接口)" -ForegroundColor Green }
    else { Write-Host '  ST-Link: 未找到！' -ForegroundColor Red; exit 2 }
}

$openocd = (Get-Command openocd -ErrorAction SilentlyContinue).Source
if (-not $openocd) { Write-Host '  找不到 openocd.exe（不在 PATH 里）' -ForegroundColor Red; exit 2 }

Get-Process openocd -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

# ---------- 2. 逐个速率尝试 ----------
function Invoke-Attempt {
    param([int]$Speed, [string]$ExtraCfg, [string]$Label)
    $err = Join-Path $work "probe-$Speed.err.log"
    $out = Join-Path $work "probe-$Speed.out.log"
    Remove-Item $err, $out -Force -ErrorAction SilentlyContinue
    $a = @('-f', $Cfg, '-c', "adapter speed $Speed")
    if ($ExtraCfg) { $a += @('-c', $ExtraCfg) }
    $a += @('-c', 'init', '-c', 'halt', '-c', 'mdw 0xe000ed00 1', '-c', 'mdw 0x004a7000 8',
            '-c', 'resume', '-c', 'shutdown')
    $line = ($a | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
    $p = Start-Process -FilePath $openocd -ArgumentList $line -WorkingDirectory $repo `
        -RedirectStandardError $err -RedirectStandardOutput $out -PassThru -WindowStyle Hidden
    if (-not $p.WaitForExit(8000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
    $text = ''
    if (Test-Path $err) { $text += (Get-Content $err -Raw) }
    if (Test-Path $out) { $text += (Get-Content $out -Raw) }
    $cpuid = $null; $model = $null
    if ($text -match 'e000ed00:\s*([0-9a-fA-F]{8})') { $cpuid = $Matches[1].ToLower() }
    if ($text -match '004a7000:\s*([0-9a-fA-F ]+)') {
        $words = $Matches[1].Trim().Split(' ') | Where-Object { $_ -match '^[0-9a-fA-F]{8}$' }
        $bytes = foreach ($w in $words) {
            $v = [Convert]::ToUInt32($w, 16)
            [byte]($v -band 0xff); [byte](($v -shr 8) -band 0xff)
            [byte](($v -shr 16) -band 0xff); [byte](($v -shr 24) -band 0xff)
        }
        $s = -join ($bytes | ForEach-Object { if ($_ -ge 32 -and $_ -lt 127) { [char]$_ } else { '.' } })
        if ($s -match 'ZKC26B-NAE4') { $model = 'ZKC26B-NAE4' } elseif ($s.Trim('.')) { $model = $s.Trim('.') }
    }
    [pscustomobject]@{ Speed = $Speed; Label = $Label; Ok = ($cpuid -eq '410fc241'); Cpuid = $cpuid; Model = $model; Text = $text }
}

Write-Head 'SWD 连接尝试'
$results = @()
foreach ($s in $Speeds) {
    $r = Invoke-Attempt -Speed $s -ExtraCfg '' -Label 'normal'
    $results += $r
    if ($r.Ok) { Write-Host ("  {0,5} kHz : 成功 (CPUID=0x{1})" -f $s, $r.Cpuid) -ForegroundColor Green }
    elseif ($r.Text -match 'cannot read IDR') { Write-Host ("  {0,5} kHz : 无应答 (cannot read IDR)" -f $s) -ForegroundColor Yellow }
    elseif ($r.Text -match 'unable to find a matching') { Write-Host ("  {0,5} kHz : 找不到探针" -f $s) -ForegroundColor Red }
    elseif ($r.Text -match 'open failed') { Write-Host ("  {0,5} kHz : 探针打开失败（被占用?）" -f $s) -ForegroundColor Red }
    else { Write-Host ("  {0,5} kHz : 失败 (其他错误)" -f $s) -ForegroundColor Yellow }
    if ($r.Ok) { break }
}

# 全部失败时，再试一次 connect-under-reset（需要 GP1/ RST 接到板子 RST）
if (-not ($results | Where-Object Ok)) {
    Write-Host '  再试 connect-under-reset（GP1→RST）…'
    $r = Invoke-Attempt -Speed 100 -ExtraCfg 'reset_config srst_only srst_nogate connect_assert_srst' -Label 'srst'
    $results += $r
    if ($r.Ok) { Write-Host ("  100 kHz + srst : 成功 (CPUID=0x{0})" -f $r.Cpuid) -ForegroundColor Green }
    else { Write-Host '  100 kHz + srst : 失败' -ForegroundColor Yellow }
}

# ---------- 3. 结论 ----------
Write-Head '结论'
$ok = $results | Where-Object Ok | Select-Object -First 1
if ($ok) {
    Write-Host ("  可以连上！速率 {0} kHz，CPUID=0x{1}" -f $ok.Speed, $ok.Cpuid) -ForegroundColor Green
    if ($ok.Model) { Write-Host ("  板型识别: {0}" -f $ok.Model) -ForegroundColor Green }
    Write-Host '  下一步：双击 备份固件_Pico.cmd 做整片备份'
    exit 0
}

$last = $results[-1]
$pin = ''
if ($last.Text -match 'SWCLK/TCK = (\d) SWDIO/TMS = (\d)') { $pin = "SWCLK=$($Matches[1]) SWDIO=$($Matches[2])" }
Write-Host '  连不上：探针正常，但芯片在 SWD 上没有任何应答。' -ForegroundColor Red
if ($pin) { Write-Host "  探针读到的引脚状态: $pin （SWDIO 期望为 1）" -ForegroundColor Yellow }
Write-Host '  请依次检查：' -ForegroundColor Cyan
Write-Host '   1) SWD 焊盘对 GND 电压应为 ~3.3V；若 0V → 焊盘没连到芯片或短路'
Write-Host '   2) SWC 焊盘应为 0V（空闲低）；RST 应为 3.3V'
Write-Host '   3) BOOT 焊盘分别测“悬空上电”和“接 GND 上电”两种情况'
Write-Host '   4) Pico GND 与板子 GND 必须导通'
Write-Host '   5) 仍不行 → 调试口可能被锁，改走 UART ISP（BOOT 低 + GPIO5/6 接 Pico GP4/GP5）'
exit 1
