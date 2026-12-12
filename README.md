# OpenDisplay for ZKC21B-NAE4（122×250 四色墨水屏）

> **目标板**：ZKONG **ZKC21B-NAE4** ESL（PCB 丝印 `ZK_EL_OM26V/26SM/26SF_V1.3`）
> **硬件**：OnMicro **OM6626B**（Cortex-M4F，1 MB 片内 SFlash，80 KB SRAM）+ **122×250** 四色墨水屏（JD79661 兼容）+ RGB LED + NTAG（NFC 旁路）
> **状态**：屏幕驱动、BLE 传图、日历页、图片掉电保存、空闲深睡都已在真机跑通

本项目是 [OpenDisplay](https://github.com/OpenDisplay/Firmware_Unified) 在 ZKC21B-NAE4 上的移植：
沿用 OpenDisplay 的 BLE 协议（服务/特征 UUID `0x2446`），按本板的面板时序和分辨率为 122×250 重写了刷屏路径，
并补上了日历页、对时、图片持久化和低功耗。

> [!WARNING]
> 非官方移植，按现状提供，不保证量产可用；首次写入前请务必备份整片 flash。

---

## 1. 最终参数（关键）

| 参数 | 值 | 说明 |
|---|---|---|
| 可见分辨率 | **122 × 250** | 面板实际显示区 |
| 控制器 RAM 行宽 | **128 像素（32 字节）** | `0x61` 命令必须发 128，否则数据错位 |
| 主机帧格式 | **7,625 字节** = 122×250÷4 | 上位机按连续 2bpp 发送 |
| 面板缓冲 | **8,000 字节** = 32×250 | 每行补齐到 32 字节后再送屏 |
| 颜色 | 黑 / 白 / 黄 / 红，2 bit/像素 | 高 2 位为最左像素 |
| 运行频率 | 32 MHz（XTAL32M，DCDC 使能） | 64 MHz 需要 `drv_pmu_xtal32m_x2_startup()`，当前未用 |

### 踩过的三个坑

1. **122 不能被 4 整除**：主机 30.5 字节/行，控制器按 32 字节/行取数 → 每行错位，越错越斜。
2. **只改数据步长不够**：`0x61` 分辨率寄存器也必须报 **128**（控制器 RAM 宽），否则它仍按 122 解析，一样错位。
3. **必须重打包**：上位机发的是连续 7,625 字节，刷屏前要逐像素展开成 8,000 字节的面板格式（`repack_panel_frame()`）。

---

## 2. 代码改动

| 文件 | 改动 |
|---|---|
| `targets/om6626/src/od_port.h` | 新增 `OD_STRIDE=128`、`OD_PANEL_BYTES=8000`；`OD_IMAGE_BYTES` 保持主机格式 7,625；`OD_WIDTH/HEIGHT=122/250` |
| `targets/om6626/src/panel.c` | `0x61` 参数由 `OD_WIDTH` 改为 `OD_STRIDE`（发 128 × 250） |
| `targets/om6626/src/boot.c` | 开机画面按 122×250 重排；`fill()` 用 `OD_STRIDE` 寻址；二维码位置参数化 |
| `targets/om6626/src/protocol.c` | 新增 `panel_frame[8000]` 与 `repack_panel_frame()`；`begin_refresh()` 与 `od_show_boot_banner()` 改用面板缓冲；上传的图片写入 flash 图片区，开机自动回显 |
| `targets/om6626/src/cal_page.c` | 日历页（公历 + 农历 + 周号 + 大日期），零点自动重绘 |
| `targets/om6626/src/ble.c` | 广播间隔自适应（断开/开机 0.5 s 广播 120 s，之后 5 s）；广播被停时自动重启 |
| `targets/om6626/src/main.c` | 空闲进 retention deep sleep（面板刷新/传输期间持锁），上电 30 s 内保持清醒便于刷机 |
| `tools/flash.py` | 刷机兼容补丁（见第 4 节） |

### flash 分区

| 区域 | 地址 | 大小 | 说明 |
|---|---|---|---|
| boot + CPFT | `0x400000`–`0x403FFF` | 16 KB | 原厂，勿动 |
| 应用 | `0x404000`–`0x451FFF` | 312 KB | 本固件 |
| 图片区 | `0x452000`–`0x454FFF` | 12 KB | 上传的图片（magic/length/crc32 + 7,625 B 净数据） |
| 板型描述 | `0x4A7000` | — | 原厂 |
| NVDS | `0x4F0000` | — | BLE 地址等 |

---

## 3. 构建

需要 Arm GNU 工具链（xPack `arm-none-eabi-gcc` 12.3.1）和 Python 3。SDK 已随仓库放在 `targets/om6626/.deps/`。

```sh
make build I2C=0     # 不带 NFC（SWD 独占）
make build I2C=1     # 带 NFC（I²C 与 SWD 复用 GPIO0/1）
```

Windows 上可直接用脚本（不依赖 make/sh）：

```bat
cd .toolchain
python build_win.py --i2c 1
```

产物在 `targets/om6626/build/i2c0|i2c1/`：
`opendisplay-zkc21b-nae4.bin / .hex / .elf / .map`、`ram-flash.bin`（SRAM 写入器）、`SHA256SUMS`。

刷写前先校验镜像：

```sh
python tools/image_bundle.py targets/om6626/build/i2c1
```

---

## 4. 刷机

**终端 1**：起 OpenOCD 监听，等到 `OM26_READY` 再继续。

```sh
openocd -f tools/openocd/cmsisdap.cfg -f tools/openocd/hold.tcl \
        -f tools/openocd/om26-debug-profile.tcl \
        -c "bindto 127.0.0.1" -c "tcl_port 6666" \
        -c "telnet_port disabled" -c "gdb_port disabled" \
        -c "set om26_uart keep" -c "adapter speed 1000" -c init \
        -f tools/openocd/apply-profile.tcl
```

**终端 2**：写入并复位。

```sh
python tools/flash.py --image-dir targets/om6626/build/i2c1 --write --reset
python tools/flash.py --image-dir targets/om6626/build/i2c1 --verify
```

说明：

- `apply-profile.tcl` 会校验板型字串（`ZKC21B-NAE4`）和面板描述，板子不对会直接拒绝，不会刷错；
- `--write` 默认先整片备份到 `.work/swd-*/before-flash.bin`（约 1 MB），可用环境变量 `OD_SKIP_BACKUP=1` 跳过；
- 只写应用区（`0x404000`–`0x451FFF`），图片区和 NVDS 不受影响；
- 连不上时：断电重上电（固件上电后 30 s 内不深睡），或 **BOOT 接 GND 再上电** 进 ROM ISP。

`tools/flash.py` 相对上游的改动：

1. `reg xPSR` → `reg xpsr`（OpenOCD 0.12 为小写）；
2. 进 RAM loader 前先 `halt`；
3. 轮询 DHCSR 代替 `wait_halt`（避免 loader 抢跑导致超时）；
4. 板型校验接受 `ZKC21B-NAE4`；
5. `OD_SKIP_BACKUP=1` 可跳过每次刷写前的 1 MiB 备份；
6. 整片回读偶尔会因 flash 读缓冲出现 32 字节差异，降级为警告（逐扇区校验仍会失败则报错）。

---

## 5. 功能与验证

| 功能 | 说明 | 状态 |
|---|---|---|
| BLE 传图 | 设备名 `OD-ZKC21B`，服务/特征 UUID `0x2446`，支持 write / write-without-response / notify | 真机通过 |
| 开机画面 | 无存图时显示二维码（含 BLE 地址），有存图直接显示上次的图 | 真机通过 |
| 图片持久化 | 上传的图写入 `0x452000` 图片区（magic + length + crc32），掉电重启仍在 | 真机通过 |
| 日历页 | 公历 + 农历 + ISO 周号 + 大号日期，BLE 对时；每天零点后自动重绘 | 真机通过 |
| 低功耗 | 空闲进 retention sleep（约 µA 级），BLE 事件 / 定时器唤醒 | 真机通过（`od_loops` 约 1 次/秒） |
| 广播 | 固定 0.5 s 间隔，任何时候都搜得到（约 20 µA 平均）；连接断开后自动恢复 | 真机通过（空中抓包 22–34 包/分钟，持续 >9 分钟） |
| 电池电压 | Pin30/GPIO12（ADC06 直连 VCC）采样并标定；每 5 分钟一次，连接后 2 s 内补采；广播 MSD 与厂商命令 `0x00A4` 均可读 | 真机通过（万用表 3.292 V ↔ 固件 3.296 V；GPIO12 与内部 VBAT 两路一致） |

SWD 可直接读这些调试量（`arm-none-eabi-nm` 找地址）：`od_adv_running`、`od_adv_stops`、`od_adv_intv`、
`od_adv_tries`、`od_adv_err`、`od_sleep_block`、`od_loops`、`od_deep_sleeps`、
`od_batt_mv`、`od_batt_code`、`od_batt_alt`、`od_batt_flags`、`od_batt_count`。

用 `py-opendisplay` 或 OpenDisplay Toolbox 传图：

```sh
uv run --no-project --with "py-opendisplay[cli]==8.3.1" --python 3.13 \
   opendisplay upload --device OD-ZKC21B --dither-mode none examples/four-colors.png
```

---

## 6. 已知限制 / 后续

- **时间精度**：32k 走内部 RC（±500 ppm，约每天漂 40 秒），`cal_epoch()` 没有 ppm 修正；要准需换成 32.768 kHz 晶振或按实测 ppm 补偿；
- 四色全屏刷新约 15–20 秒，刷新期间面板功耗主导，属面板特性，无法靠固件改善；
- 农历数据只覆盖代码里生成的年份区间（`calendar_data.h`），超出范围时农历行显示为空；
- NFC（NTAG）只是旁路读写，不参与传图；i2c1 变体下 I²C 与 SWD 复用 GPIO0/1；
- 深睡下若广播反复被停，固件会置 `od_sleep_block` 放弃深睡以保证能被搜到（宁可费电）。

---

## 致谢

- **OpenDisplay**：固件框架、BLE 协议、boot 画面设计，GPL-3.0（见 [LICENSE](LICENSE)）
  · [Firmware_Unified](https://github.com/OpenDisplay/Firmware_Unified) · [OpenDisplay/Firmware](https://github.com/OpenDisplay/Firmware)
- **FreeInk / OnMicro**：OM6626 SDK 与板级参考 · [freeink](https://github.com/zxcirr/freeink)
- **Richard Moore / Project Nayuki**：二维码编码器（MIT）

本项目与 Zkong（智坤）无关，非官方、未获其背书。
