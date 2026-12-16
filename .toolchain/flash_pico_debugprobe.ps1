# Wait for a Pico in BOOTSEL mode (RPI-RP2 volume), copy debugprobe_on_pico.uf2,
# then wait until the CMSIS-DAP interface appears again.
$ErrorActionPreference = 'Continue'
$uf2 = Join-Path (Split-Path -Parent $PSScriptRoot) '.toolchain\debugprobe_on_pico.uf2'
if (-not (Test-Path $uf2)) { Write-Output "missing $uf2"; exit 2 }

Write-Output "waiting for RPI-RP2 (hold BOOTSEL while plugging the Pico)..."
$deadline = (Get-Date).AddMinutes(4)
$copied = $false
while ((Get-Date) -lt $deadline) {
    $vol = Get-Volume -ErrorAction SilentlyContinue |
        Where-Object { $_.FileSystemLabel -eq 'RPI-RP2' -and $_.DriveLetter } |
        Select-Object -First 1
    if ($vol) {
        $dest = "$($vol.DriveLetter):\debugprobe_on_pico.uf2"
        for ($try = 1; $try -le 5; $try++) {
            try {
                Copy-Item -LiteralPath $uf2 -Destination $dest -Force -ErrorAction Stop
                Write-Output "copied -> $dest"
                $copied = $true
                break
            } catch {
                Write-Output "copy attempt $try failed: $($_.Exception.Message)"
                Start-Sleep -Milliseconds 800
            }
        }
        if ($copied) { break }
    }
    Start-Sleep -Milliseconds 700
}

if (-not $copied) { Write-Output 'TIMEOUT: RPI-RP2 volume never appeared'; exit 2 }

Write-Output 'UF2 copied, waiting for the Pico to reboot as CMSIS-DAP...'
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    $dev = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
        Where-Object { $_.InstanceId -match 'VID_2E8A&PID_000C&MI_00' }
    $vol2 = Get-Volume -ErrorAction SilentlyContinue | Where-Object { $_.FileSystemLabel -eq 'RPI-RP2' }
    if ($dev -and -not $vol2) {
        Write-Output 'OK: Debugprobe on Pico running (CMSIS-DAP v2 enumerated)'
        exit 0
    }
}
Write-Output 'WARN: UF2 copied but CMSIS-DAP v2 not detected yet (unplug/replug the Pico)'
exit 1
