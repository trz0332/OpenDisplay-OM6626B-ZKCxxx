# OpenDisplay on ZKONG ESL（OM6626B 双板移植）

> 一个仓库（`OpenDisplay-OM6626B-ZKCxxx`），两块价签：
> **ZKC21B-NAE4（2.13" 122×250）** 与 **ZKC42B-NE4（4.2" 400×300）**，都是四色墨水屏 + OM6626B。
>
> 基于 [OpenDisplay](https://github.com/OpenDisplay/Firmware_Unified) 的 BLE 协议移植：
> 服务/特征 UUID `0x2446`，上位机（网页 / py-opendisplay）直接传图。

### 型号命名规则

ZKONG 的价签型号按 `ZKC` + 三组信息拼成，例如 **ZKC21BE4**：

| 段 | 含义 | 例子 |
|---|---|---|
| `ZKC` | 产品系列（ZKONG 电子价签） | `ZKC` |
| `21` | **屏幕对角尺寸**（整数，单位英寸 ×10） | `21` = 2.1 寸级（实际 2.13"）、`42` = 4.2" |
| `B` | **蓝牙**（Bluetooth） | `B` = BLE |
| `E4` | **屏幕颜色数** | `E4` = 四色（黑/白/黄/红） |

所以：

- `ZKC21B**E4**` → 2.13 寸四色 BLE 价签，设备名 `OD-21BNE4-XXXXXX`
- `ZKC42B**E4**` → 4.2 寸四色 BLE 价签，设备名 `OD-42BNE4-XXXXXX`
- 板型全名后面的 `-NAE4` / `-NE4` 是 ZKONG 的板级/批次后缀，固件里用它做板型校验（`0x4A7000`）。

> [!WARNING]
> 非官方移植，按现状提供，不保证量产可用。**首次写入前务必整片备份 flash**
> （2.13" 的备份见 `backup/variants/`，4.2" 见 `backup/zk42/`）。

---

## 1. 两块板对照

| 项目 | **ZKC21B-NAE4**（2.13"） | **ZKC42B-NE4**（4.2"） |
|---|---|---|
| 板型串（`0x4A7000`） | `ZKC21B-NAE4`（`0x6b2`） | `ZKC42B-NE4`（`0x6b3`） |
| MCU | OM6626B，1 MB SFlash，80 KB SRAM | 同上 |
| 屏幕 | 122×250 四色（BWRY），JD79661 兼容 | 400×300 四色（BWRY），UC8159/JD79661 指令族 |
| 2bpp 帧 | 7,625 B（主机格式）/ 8,000 B（面板，行宽补到 128 px） | 30,000 B（400 可被 4 整除，无需重打包） |
| 面板缓冲 | 独立的 `panel_frame[8000]` | **直接复用 `image[]`**（省 30 KB RAM） |
| 颜色映射 | 2=黄 3=红（与协议一致） | 与协议一致（**不做交换**） |
| 方向 | host 侧补偿（rotate 90 + mirror-y） | 面板 `0x11=0x00`（X/Y 反向），软件不转 |
| 图片掉电保存 | **有**（`0x452000`，12 KB） | **无**（30 KB 放不下，见 §5） |
| BLE 名称 | `OD-21BNE4-` + 6 位地址 | `OD-42BNE4-` + 6 位地址 |
| 固件版本 | 0.2.12 | 0.2.12 |
| 工程目录 | 同一个 `targets/om6626`，编译时用 `--board` 选：`21` / `42` | ⬅ 同上 |
| 细节文档 | [targets/om6626/README.md](targets/om6626/README.md)（两块板都在这一份里） | ⬅ 同上 |
| OTA | 0.2.x 起支持 BLE OTA（bootloader + 暂存区 + 应用槽） | ⬅ 同上，见 [docs/ota.md](docs/ota.md) |

两块板**都不做深睡**（2026-12-12 起）：主循环常开，靠广播间隔省电。原因见 §6。

---

## 2. BLE 协议（两块板相同）

```
Service  6E400001-B5A3-F393-E0A9-E50E24DCCA9E
CMD      6E400002-...  write + notify
DATA     6E400003-...  write（u32 offset + ≤240 B）
```

- CMD 载荷 = `[opcode, seq, payload…]`，应答 = `[opcode, seq, status, …]`
- 指令：`0x01 INFO`、`0x02 BEGIN`、`0x03 COMMIT`、`0x04 ABORT`、`0x05 CLEAR`
- 传图：`0x0070 START` / `0x0071 DATA` / `0x0072 END`，整帧 CRC32 校验
- 图像格式：2bpp、MSB 优先、`0=黑 1=白 2=黄 3=红`
- 厂商扩展：`0x00A0` 对时（10 字节 CTS）、`0x00A2` 页面模式（0=图 / 1=日历 / 2=刻度 / 3=首页）
- OTA（0.2.x 起）：`0x00B0` BEGIN / `0x00B1` DATA / `0x00B2` END / `0x00B3` ABORT，
  详见 [docs/ota.md](docs/ota.md)

完整定义见 `include/opendisplay_protocol.h`。

---

## 3. 构建

需要 **xPack arm-none-eabi-gcc 12.3.1**（14.x 与 SDK 的 BLE ROM 库不兼容）和 Python 3。
SDK 不随仓库提交（`.deps/` 已忽略），首次构建按脚本自动拉取。

Windows 上不依赖 make/sh：

两块板共用一套源码，**编译参数选板子**：

```bat
cd .toolchain
python build_win.py --board 21 --i2c 0     rem 2.13" ZKC21B-NE4，无 NFC
python build_win.py --board 21 --i2c 1     rem 2.13"，带 NFC
python build_win.py --board 42 --i2c 0     rem 4.2"  ZKC42B-NE4
python build_win.py --board 42 --i2c 1     rem 4.2"，带 NFC（RAM 97%，很紧）
```

`--board 42` 会加 `-DOD_BOARD_42=1` 并换成板级源文件（`panel_42.c` / `boot_42.c` / `cal_42.c`）。

产物在 `targets/om6626/build/board<21|42>/i2c<N>/`：
`opendisplay-zkc21b-nae4.bin / .hex / .elf / .map`、`ram-flash.bin`、`SHA256SUMS`。

### 源码怎么分

| 文件 | 谁用 | 说明 |
|---|---|---|
| `src/main.c` `ble.c` `protocol.c` `board.c` `led.c` `calendar.c` `cal_page.c` | **共用** | 主循环、BLE 协议、传图、板级 IO、日历数据层 |
| `src/od_board.h` | **共用** | 板级差异集中在这里（几何、名字前缀、颜色交换、掉电保存、版本号） |
| `src/panel_21.c` / `panel_42.c` | 板级 | 面板初始化序列与刷屏状态机 |
| `src/boot_21.c` / `boot_42.c` | 板级 | 启动页（型号/ID/FW + 微信小程序码 + 原二维码） |
| `src/boot_code_21.h` / `boot_code_42.h` | 板级 | 启动页小程序码 1bpp 位图（`.toolchain/gen_boot_code.py` 生成） |
| `src/cal_21.c` / `cal_42.c` | 板级 | 日历页排版（只画，数据由 `cal_page.c` 给） |

改主逻辑 → 只改共用文件，两块板同时生效；改显示/排版 → 只动对应板级文件。

---

## 4. 刷机

两块板都是 SWD（CMSIS-DAP / Pico debugprobe：`GP2→SWC`、`GP3→SWD`、`GND→GND`）。

```bat
D:\Seafile\OM6626B\刷机_42.cmd      rem 4.2"，默认 targets/om6626/build/board42/i2c0
D:\Seafile\OM6626B\flash_clock.cmd  rem 2.13"，默认 targets/om6626/build/board21/i2c0
```

4.2" 的目标休眠后 SWD 会关闭，脚本用“抢连 + 暂停看门狗 + 分块写入”的方式重试；
运行时按提示给板子断电重上电即可。板型校验、看门狗暂停、逐扇区校验都在 `tools/flash.py` 里。

---

## 5. 上位机页面（`toolbox/`）

`墨水屏价签.html`（`index.html` 是同一份副本）单文件、无外部依赖：

- 连接 → 选图 → 自动量化成四色 → 分块上传 → 等刷屏完成；
- **按设备名自动识别型号**：名字含 `42BNE4` → 400×300 / 30,000 B；否则 122×250 / 7,625 B；
- URL 带 `?n=<设备名>` 时（NFC 碰一碰 / 扫启动页二维码），连接时**只列出这一台**；
- 需要 HTTPS 或 localhost（Web Bluetooth 的安全上下文要求）。

---

## 6. 已知限制

- **无深睡**：两块板都是常开，空闲约 2–3 mA。要省电必须先恢复 retention sleep（数据手册 1.2 µA），
  单纯关广播只省 1%（广播本身才 15–40 µA）。
- **4.2" 不做图片持久化**：一帧 30 KB，塞不进 `0x452000` 的 12 KB 保留区；可选方案是压缩存储或把图片区挪到槽尾。
- **4.2" RAM 余量小**：78.5 / 81.5 KB（96%），再加功能会爆。
- **日历页时间不持久**：`time_valid` 在 RAM，掉电后需上位机重新对时；32k 走内部 RC，约每天漂 40 秒。
- **4.2" 日历布局**是按 400×300 重新排的（表头黑/红底白字、格内小号农历、底部四段），
  2.13" 仍是原来的竖版 250×122 布局。
- NFC（NTAG）只在 2.13" 的 `i2c1` 变体里启用，且与 SWD 复用 GPIO0/1；有调试器时固件会主动跳过 I²C。

---

## 7. 目录结构

```text
include/                 OpenDisplay 协议结构体与命令码（两块板共用）
targets/om6626/          唯一固件工程（--board 21 / 42 选板）
  src/                  共用逻辑 + 板级文件（panel_*/boot_*/cal_*）
tools/                   flash.py / image_bundle.py / openocd 配置
toolbox/                 网页上位机（单文件）
.toolchain/              构建与刷机脚本（build_win.py、flash_*.ps1）
backup/                  出厂备份（2.13" 变体 + 4.2" 1 MiB）
docs/                    刷机指南、逆向笔记
```

## 8. 致谢

- **OpenDisplay**：协议与固件框架（GPL-3.0）
- **OnMicro**：OM6626 SDK（BSD-3）
- **FreeInk / zxcirr**：OM6626 上的板级参考
