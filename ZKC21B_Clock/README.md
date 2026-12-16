# ZKC21B 时钟（OM6626B）

用 ZKONG **ZKC21B-NAE4**（OM6626B + 122×250 四色墨水屏）实现电子时钟，
功能对标 `D:\Seafile\da1458\HMCLOCK`（盒马时钟）。

> 独立工程：
> - 不修改 `D:\Seafile\da1458\HMCLOCK`（只参考其 README 描述的功能）；
> - 不修改 `D:\Seafile\OM6626B\OpenDisplay-OM6626B`（只把它当作可用的硬件/构建基线复制了一份）。

## 1. 当前进度

| 功能 | 状态 |
|---|---|
| 时间/日期/星期显示 | ✅ 已实现 |
| 每分钟自动全屏刷新 | ✅ 已实现 |
| 农历（1900–2099，含闰月） | ✅ 已实现 |
| 二十四节气（2000–2099，当天显示） | ✅ 已实现 |
| BLE 对时（标准 Current Time Service 0x1805 / 0x2A2B） | ✅ 已实现 |
| 设备名 `OD` + MAC 后 6 位，放主广播包 | ✅ 已实现 |
| 电量显示 | ⚠️ 固定 100%（板上电池分压未确认） |
| 节假日 | ⏳ 待实现（需年度公告表） |
| 时间校准（晶振微调） | ⏳ 未实现 |
| BLE OTA | ⏳ 未实现 |
| 中文界面（农历/节气汉字） | ⏳ 需 CJK 字库；当前为 ASCII：`L10-29`、`DAXUE` |

## 2. 硬件

| 项目 | 参数 |
|---|---|
| MCU | OM6626B，Cortex-M4 @64 MHz，1 MB SFlash，80 KB SRAM |
| 屏幕 | 122×250 四色（黑/白/黄/红），JD79661 兼容 |
| 显示参数 | 可见 122 列；控制器行宽 **128（32 B/行）**；面板缓冲 8,000 B |
| 指示灯 | RGB LED（GPIO 4/18/17，低有效） |
| NFC | NT3H1201（本工程未使用） |

引脚与几何常量见 `targets/om6626/src/od_port.h`。

## 3. 目录

```
ZKC21B_Clock/
├─ build_clock.py                构建脚本（只读引用移植工程的 SDK 依赖）
├─ targets/om6626/src/
│  ├─ clock.c / clock.h          时钟状态、UI 渲染、CTS 对时
│  ├─ calendar.c / calendar.h    农历与节气换算
│  ├─ calendar_data.h            生成的农历表 + 节气表（约 14 KB 源文件）
│  ├─ ble.c                      BLE 广播 + CTS 服务
│  ├─ main.c                     初始化与主循环
│  ├─ panel.c / board.c / led.c  屏幕、板级、LED（来自移植工程）
│  └─ od_port.h                  引脚/几何常量
└─ tools/, include/              来自移植工程，未使用
```

## 4. 构建

```powershell
cd D:\Seafile\OM6626B\ZKC21B_Clock
python build_clock.py --i2c 0
```

- 工具链：`D:\Tools\xpack-arm-none-eabi-gcc-12.3.1-1.2`
- SDK / uzlib / qrcode：只读引用 `OpenDisplay-OM6626B\targets\om6626\.deps\`
- 产物：`targets\om6626\build\i2c0\opendisplay-zkc26b-nae4.bin`（约 155 KB）

农历/节气数据由 `.toolchain\gen_calendar.py` 生成（依赖 `lunardate`、`cnlunar`），
换算逻辑已用参考库逐日校验（含 2025 闰六月）。

## 5. 刷机

与移植工程相同（Pico CMSIS-DAP / ST-Link）：

```powershell
# 终端 1
cd D:\Seafile\OM6626B\OpenDisplay-OM6626B
openocd -f tools/openocd/cmsisdap.cfg -f tools/openocd/hold.tcl -f tools/openocd/om26-debug-profile.tcl `
  -c "bindto 127.0.0.1" -c "tcl port 6666" -c "telnet port disabled" -c "gdb port disabled" `
  -c "set om26_uart keep" -c "adapter speed 1000" -c init `
  -f "D:/Seafile/OM6626B/.toolchain/apply-profile-zkc21b.tcl"

# 终端 2
cd D:\Seafile\OM6626B
$env:OD_SKIP_BACKUP='2'
python flash_win.py --image-dir "D:\Seafile\OM6626B\ZKC21B_Clock\targets\om6626\build\i2c0" --write
```

> 会覆盖设备上的 OpenDisplay 固件；随时可用 `backup\variants\122x250_v13` 刷回。

## 6. 蓝牙对时

设备广播名 = `OD` + MAC 后 6 位（本机 `ODC7F607`），服务为 **Current Time Service (0x1805)**，
特征 **Current Time (0x2A2B)** 可写，10 字节 BLE CTS 结构：

```
year(LE16) month day hour minute second day_of_week fractions adjust_reason
```

用 nRF Connect 等支持 CTS 的 App 写入即可，设备收到后立即重绘。

## 7. 后续计划

1. 节假日表（2025–2030 法定节假日）；
2. 中文界面：生成 16×16 CJK 子集字库（农历月日、24 节气名、星期）；
3. 电量：确认板上电池分压后用 GPADC 读取；
4. 时间校准：BLE 命令微调 PMU 计时基准（ppm 补偿）；
5. OTA 与低功耗（每分钟唤醒刷新后回 retention）。
