# V20 — 电池电压（重新实现，双通道交叉校验）

2026-12-11。基于 V19（`239f6f4` + §14.10 的深睡/广播修复），在其上新增电池电压采样。

## 为什么要重做

§14.5（V16）已经把读数修对过，但 §14.8.3 因为"ADC 读数不可靠"整段删掉。这次的不同点：

1. **独立模块**（`src/batt.c`），不再和日历页搅在一起；
2. **双通道交叉校验**：GPIO12（Pin30/ADC06）与芯片内部 VBAT 通道各采一遍，两路码值都留档；
3. **合理性窗口**：code 7000–16200（≈1.59–3.68 V）之外一律报 0 = 未知，不编数字；
4. **功耗可控**：5 分钟一次（60 s 会把 CR2032 一年多耗 ~60 mAh），连接后 2 s 补采一次；
5. **三个读法**：广播 MSD、厂商命令 `0x00A4`、SWD 全局变量。

## 文件

| 文件 | 改动 |
|---|---|
| `src/batt.c` / `src/batt.h` | 新增 |
| `src/main.c` | `od_batt_probe()` + 主循环 `od_batt_tick()` |
| `src/ble.c` | MSD 填 10 位电压；连接事件补采 |
| `src/protocol.c` | 厂商命令 `0x00A4` |
| `src/od_port.h` | 版本 → 0.1.16 |
| `tools/flash.py`（仓库内） | 修 `check_board()` 缺冒号的语法错误 |

## 标定

2026-12-11 用万用表重新锚定：**万用表 3.292 V == code 12632**（0.2606 mV/码，满量程 ≈17.1 V）。

```c
#define BATT_CAL_CODE  12632u   /* 万用表 3.292 V 时的码值 */
#define BATT_CAL_MV    3292u
#define BATT_TRIM_PM   1000u    /* 单点修正：表 3.30V、固件 3.20V → 1031 */
```

> 旧的 `3000 / 13224` 锚点偏低 15%（按今天的数反推，当时那个码值其实是 3.45 V）。
> 换板/换表复标时只需改 `BATT_CAL_CODE` / `BATT_CAL_MV`。

## 刷入与实测（本板 ZKC21B-NAE4）

产物：`i2c0/opendisplay-zkc21b-nae4.bin`，**172,408 B**（应用区 312 KB，余量充足）。

```bat
python D:\Seafile\OM6626B\flash_win.py --image-dir D:\Seafile\OM6626B\backup\variants\v20_batt_vcc\i2c0 --write --reset
```

| 项目 | 结果 |
|---|---|
| 万用表 VCC | **3.292 V** |
| 固件读数（SWD 与 BLE 一致） | **3296 mV**（code 12648）→ 差 4 mV（0.12%） |
| 开机采样 | flags `0x0B`（两路都有效 + 已交叉校验） |
| 两路一致性 | GPIO12 与内部 VBAT 通道码值完全相同 |
| BLE 广播 MSD | 3300 mV（10 mV 量化） |
| BLE `0x00A4` | 3296 mV / code 12648 / alt 12648 / flags 1 |
| 连接补采 | `od_batt_count` 1 → 2 |

## 读取方法

```bat
rem 广播 MSD + 0x00A4（需要本机 BLE 适配器）
python D:\Seafile\OM6626B\.toolchain\ble_batt.py

rem SWD（需要先起 OpenOCD 监听）
python D:\Seafile\OM6626B\.toolchain\swd_read.py globals --elf <elf>
```

`0x00A4` 回包：`[00, A4, mv_lo, mv_hi, code_lo, code_hi, alt_lo, alt_hi, flags]`，
flags bit0 = GPIO12 有效，bit1 = VBAT 通道有效，bit2 = 用的是 VBAT，bit3 = 本次交叉校验，
bit4 = 因刷屏推迟。

## 回退

```bat
python D:\Seafile\OM6626B\flash_win.py --image-dir D:\Seafile\OM6626B\backup\variants\v19_sleep_adv\i2c0 --write --reset
```
