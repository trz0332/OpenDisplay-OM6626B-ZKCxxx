# 固件工程（ZKC21B-NE4 与 ZKC42B-NE4 共用）

> 一套源码，两块板。**主逻辑只有一份**，显示/启动页/日历排版各板一份，编译时用 `--board` 选。
>
> | 板子 | 参数 | 面板 |
> |---|---|---|
> | ZKC21B-NAE4 | `--board 21` | 122×250 四色（行宽 128，需重打包） |
> | ZKC42B-NE4 | `--board 42` | 400×300 四色（行宽 400，无需重打包） |

## 1. 源码结构

| 文件 | 作用 |
|---|---|
| `src/od_board.h` | **板级差异总开关**：几何、BLE 名字前缀、颜色交换、掉电保存、版本号 |
| `src/main.c` | 主循环（不睡眠）：`evt_schedule / od_panel_poll / cal_tick / od_ble_poll` |
| `src/ble.c` | 广播、GATT、OpenDisplay 命令分发、MSD |
| `src/protocol.c` | 传图流水线：START/DATA/END、CRC、重打包、送屏、掉电保存 |
| `src/board.c` | 引脚、SPI/I²C、面板 GPIO、SWD 复用保护 |
| `src/led.c` / `src/calendar.c` / `src/cjk_cal.h` | RGB 灯、农历换算、字库 |
| `src/cal_page.c` | 日历数据层：对时、日期推进、零点定时、`struct cal_view` |
| **`src/panel_21.c` / `panel_42.c`** | 面板初始化序列 + 刷屏状态机 |
| **`src/boot_21.c` / `boot_42.c`** | 启动页排版（型号 / ID / FW / BWRY + 红色完整 MAC + 微信小程序码 + 原二维码） |
| **`src/boot_code_21.h` / `boot_code_42.h`** | 启动页小程序码 1bpp 位图（`.toolchain/gen_boot_code.py` 生成） |
| **`src/cal_21.c` / `cal_42.c`** | 日历页排版（只画，数据来自 `cal_page.c`） |
| `src/ota.c` / `ota.h` | 应用侧 OTA 接收（暂存区写入、SHA-256、暂存头） |
| `src/ota_boot.c` | OTA bootloader（校验暂存镜像并搬到应用槽） |
| `src/ota_layout.h` | OTA 分区布局常量（app/boot/暂存区/应用槽） |
| `src/ota_sha.h` | 把 SDK 的小端 SHA-256 输出转成协议用的标准摘要 |

改主逻辑 → 只动共用文件，两块板同时生效。改显示 → 只动对应板级文件。

OTA 的详细布局、首次 SWD 迁移和客户端用法见 [`docs/ota.md`](../../docs/ota.md)。

## 2. 构建

```bat
cd .toolchain
python build_win.py --board 21 --i2c 0     rem 2.13"，无 NFC
python build_win.py --board 21 --i2c 1     rem 2.13"，带 NFC
python build_win.py --board 42 --i2c 0     rem 4.2"
python build_win.py --board 42 --i2c 1     rem 4.2"，带 NFC（RAM 97%）
```

产物：`build/board<21|42>/i2c<N>/opendisplay-zkc21b-nae4.bin`（+ `.hex/.elf/.map`、`ram-flash.bin`、`SHA256SUMS`）。

`--board 42` 会加 `-DOD_BOARD_42=1`，并换成 `panel_42.c / boot_42.c / cal_42.c`。

## 3. 两块板的差异（都在 `od_board.h`）

| 宏 | 2.13" | 4.2" |
|---|---|---|
| `OD_WIDTH/HEIGHT/STRIDE` | 122 / 250 / **128** | 400 / 300 / 400 |
| `OD_FRAME_IS_IMAGE` | 0（需要 8,000 B 面板缓冲） | 1（直接用 30,000 B 帧） |
| `OD_BLE_NAME_PREFIX` | `"OD-21BNE4-"` | `"OD-42BNE4-"` |
| `OD_SWAP_RED_YELLOW` | 0 | 0（若换玻璃后红黄反了就改 1） |
| `OD_IMG_STORE_ENABLE` | 1（`0x452000`，12 KB） | 0（30 KB 放不下） |
| `OD_FW_PATCH` | 14 | 14 |

### 2.13" 的三个坑

1. **122 不能被 4 整除**：主机 30.5 B/行，控制器按 32 B/行取数 → 每行错位，越错越斜；
2. **`0x61` 也必须报 128**（控制器 RAM 宽），否则它仍按 122 解析；
3. **必须重打包**：把 7,625 B 主机帧展开成 8,000 B 面板格式。

### 4.2" 的两个坑

1. **扫描方向反 180°**：初始化表用 `0x11 = 0x00`（X/Y 都反向），软件不旋转，
   这样启动页二维码不会倒；
2. **颜色码与 2.13" 不同**：目前与协议一致（2=黄 3=红），不需要交换。

## 4. 刷机

```bat
D:\Seafile\OM6626B\刷机_42.cmd      rem 4.2"，默认 board42/i2c0
D:\Seafile\OM6626B\flash_clock.cmd  rem 2.13"，默认 board21/i2c0
```

两块板都走 SWD（Pico debugprobe：`GP2→SWC`、`GP3→SWD`、`GND→GND`）。
目标休眠后 SWD 会关闭，脚本用“抢连 + 暂停看门狗 + 分块写入 + 逐扇区校验”重试。

## 5. 已知限制

- **不做深睡**：主循环常开，空闲约 2–3 mA；省电要先恢复 retention sleep；
- 4.2" **不做图片掉电保存**，RAM 余量 3%；
- 日历时间不持久（`time_valid` 在 RAM），需上位机 `0x00A0` 对时；32k 走 RC，日漂约 40 秒；
- NFC 只在 `i2c1` 变体启用，与 SWD 复用 GPIO0/1，有调试器时固件主动跳过 I²C。
