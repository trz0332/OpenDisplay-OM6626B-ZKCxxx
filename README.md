# OpenDisplay on ZKONG ESL（OM6626B 双板移植）

> 一个仓库（`OpenDisplay-OM6626B-ZKCxxx`），两块价签：
> **ZKC21B-NAE4（2.13" 122×250）** 与 **ZKC42B-NE4（4.2" 400×300）**，都是四色墨水屏 + OM6626B。
>
> 基于 [OpenDisplay](https://github.com/OpenDisplay/Firmware_Unified) 的 BLE 协议移植：
> 服务/特征 UUID `0x2446`，上位机（网页 / py-opendisplay）直接传图。

> **完整项目**：本仓库已包含固件源码、`.toolchain/` 构建/刷机工具、Windows 批处理、
> Python 测试、Home Assistant 集成、网页工具箱、出厂/历史备份和参考资料。
> 每个目录的含义见 §7，每个批处理/常用入口的作用见 §8。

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
| 固件版本 | 0.2.23 | 0.2.23 |
| 工程目录 | 同一个 `targets/om6626`，编译时用 `--board` 选：`21` / `42` | ⬅ 同上 |
| 细节文档 | [targets/om6626/README.md](targets/om6626/README.md)（两块板都在这一份里） | ⬅ 同上 |
| OTA | 0.2.x 起支持 BLE OTA（bootloader + 暂存区 + 应用槽） | ⬅ 同上，见 [docs/ota.md](docs/ota.md) |

两块板**都不做深睡**（2026-12-12 起）：主循环常开，靠广播间隔省电。原因见 §6。

0.2.13 起，首页/启动页在 `BWRY` 后面以红色显示完整的 6 字节 BLE MAC（例如
`C4:F2:41:C7:F6:07`），不再是名字里只有末 3 字节的 `C7F607`。

0.2.14 起，OTA 增加 6 字节 `BEGIN_SHORT` 和 19 字节 `SHA_PART` 指令，支持 iOS 微信小程序
每个 BLE 写入 ≤20 字节的限制；旧 38 字节 `BEGIN` 仍保留。详见 [docs/ota.md](docs/ota.md)。

0.2.15 起恢复电池电压采样和显示：2.13" 是日历页右栏第 5 格（如 `3.29V`），4.2" 是日历页
底部第 5 段。采样沿用 V20 测试过的 GPIO12 主通道 + 内部 VBAT 交叉校验；BLE MSD 的 10 位
电池电压字段也恢复上报。

0.2.16 修复首次电压显示停在 `--.--V`：首次采样移到开启 BLE 中断之前，日历页在首次得到
有效电压或电压变化 ≥30 mV 时自动重绘。

0.2.17/0.2.18 曾用 GPIO12 外部通道 + raw 锚点修正冷启动 `--.--V`，但这偏离了原厂
ADC 路径；0.2.19 已替换掉该方案。

0.2.19 按原厂 `0x418CFC` 重做电池采样：`ADC_CH_VBAT`、单端、`gain=1/3`（内部基准）、
`sum_num=2`、`sampling=128`，`drv_adc_read(ADC_CH_VBAT, buf, 16)` 取后 8 次平均；
并按原厂启动流程从 CPFT 加载 ADC 校准（`gain_error_vbat` 等）。不加载 CPFT 时
VBAT 路径无可用读数。`CALI_EN_VBAT` bit21 保持 0；bit21=1 会读到内部基准。

0.2.20 在原厂 VBAT 结果上增加 `BATT_GAIN_TRIM_PM = 1095`（×1.095）的实测增益修正：
TTL 3.3 V 时由 3.01 V 修正到约 3.31 V；电池 2.866 V 时由 2.62 V 修正到约 2.87 V。
该项是板级/整机补偿，不是原厂代码原有逻辑；设回 1000 即恢复纯工厂校准。

0.2.21 根据 5 组可调电源/显示对照（2.50→2.57、2.10→2.16、2.30→2.37、
2.70→2.78、3.00→3.09 V）把 `BATT_GAIN_TRIM_PM` 从 1095 调为 **1064**，
5 个点预计回到 2.50 / 2.10 / 2.30 / 2.70 / 3.00 V。0.2.21 只编译，未刷目标机。

0.2.22 修复 `OD_TICKS()` 的 32 位乘法溢出：0.2.21 的 `BATT_PERIOD_MS = 300000`
实际只有约 37.9 秒而不是 5 分钟。改用 64 位中间运算后，`OD_TICKS(300000)`
恢复为 9,830,400 ticks = 300 秒；电池电压修正仍为 1064。另保留当前工作区中
`cal_page.c` 的电池重绘阈值 30 mV → 100 mV 改动。0.2.22 只编译，未刷目标机。

0.2.23 起版本号集中到 `targets/om6626/src/od_version.h`（`OD_FW_MAJOR`、
`OD_FW_MINOR`、`OD_FW_PATCH`），`od_port.h` 和 `od_board.h` 不再重复定义；
以后升版本只改这一个文件。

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

需要：

- **xPack arm-none-eabi-gcc 12.3.1-1.2**（Windows x64；14.x 与 SDK 的 BLE ROM 库不兼容）；
- Python 3；
- OpenOCD（仅 SWD 刷机/备份需要，加入 `PATH`；配置见 `docs/openocd.md`）；
- BLE 工具/测试所需 Python 包（见 `requirements-dev.txt`）。

编译器解压后约 1.18 GB，**不提交到 Git**；首次使用执行：

```bat
安装编译工具.cmd
```

等价于 `python .toolchain/fetch_toolchain.py`：从 xPack 官方 Release 下载
`xpack-arm-none-eabi-gcc-12.3.1-1.2-win32-x64.zip`，校验 SHA-256 后解压到
`.toolchain/xpack-arm-none-eabi-gcc-12.3.1-1.2/`。已经安装在其他位置时，设置
`ARM_GCC_TOOLCHAIN` 指向该目录即可，无需重复下载。

SDK、uzlib、qrcode 也不提交（`.deps/` 已忽略）；`build_win.py` 首次检测到缺失会自动
运行 `.toolchain/fetch_deps.py` 拉取并校验，也可以手动执行。

Windows 上不依赖 make/sh：

两块板共用一套源码，**编译参数选板子**：

```bat
python .toolchain/build_win.py --board 21 --i2c 0     rem 2.13" ZKC21B-NE4，无 NFC
python .toolchain/build_win.py --board 21 --i2c 1     rem 2.13"，带 NFC
python .toolchain/build_win.py --board 42 --i2c 0     rem 4.2"  ZKC42B-NE4
python .toolchain/build_win.py --board 42 --i2c 1     rem 4.2"，带 NFC（RAM 97%，很紧）
```

也可以直接用批处理（自动选择仓库或上级目录的 `.venv`，否则用 PATH 里的 `python`）：

```bat
编译.cmd              rem 全部四个变体（2.13"/4.2" × i2c0/i2c1）
编译.cmd 21 1         rem 只编 2.13" 带 NFC
编译.cmd 42           rem 编 4.2" 的 i2c0 + i2c1
```

`--board 42` 会加 `-DOD_BOARD_42=1` 并换成板级源文件（`panel_42.c` / `boot_42.c` / `cal_42.c`）。

产物在 `targets/om6626/build/board<21|42>/i2c<N>/`：
`opendisplay-zkc21b-nae4.bin / .hex / .elf / .map`、`ram-flash.bin`、`SHA256SUMS`。

### 测试

```bat
python -m pip install -r requirements-dev.txt
python -m pytest
```

离线测试覆盖协议、客户端、图像、集成契约，以及 `tools/batch_ota.py` 的型号/版本/镜像选择。

### 源码怎么分

| 文件 | 谁用 | 说明 |
|---|---|---|
| `src/main.c` `ble.c` `protocol.c` `board.c` `led.c` `batt.c` `calendar.c` `cal_page.c` | **共用** | 主循环、BLE 协议、传图、板级 IO、电池采样、日历数据层 |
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
flash_21.cmd        rem 2.13"，默认 targets/om6626/build/board21/i2c1
刷机_42.cmd         rem 4.2"，默认 targets/om6626/build/board42/i2c1
flash_clock.cmd     rem 2.13" 快速刷机，默认 targets/om6626/build/board21/i2c0
```

4.2" 的目标休眠后 SWD 会关闭，脚本用“抢连 + 暂停看门狗 + 分块写入”的方式重试；
运行时按提示给板子断电重上电即可。板型校验、看门狗暂停、逐扇区校验都在 `tools/flash.py` 里。
时钟工程用 `刷机_时钟.cmd`（默认 `ZKC21B_Clock/targets/om6626/build/board21/i2c0`）。

### 4.1 批量 BLE 升级

脚本是 `tools/batch_ota.py`。它会扫描 BLE 标签、读取版本和型号，再按目录里的
`build/ota_test/<版本>/board21|42/i2c0|1` 选择镜像；默认只做 dry-run，不写标签。
只有当前应用已经 >= 0.2.10（已经是 bootloader + app 布局）的标签才能直接批量
OTA；更老的标签需要先用 SWD 刷一次。

```powershell
$py = "D:\Seafile\OM6626B\.venv\Scripts\python.exe"
cd D:\Seafile\OM6626B\OpenDisplay-OM6626B
```

先看会升级哪些 2.13 寸标签（不写入）：

```powershell
& $py tools\batch_ota.py --name-prefix OD-21BNE4-
```

单台升级：

```powershell
& $py tools\batch_ota.py --address C4:F2:41:C7:F6:07 --variant i2c1 --apply
```

批量升级所有 2.13 寸标签：

```powershell
& $py tools\batch_ota.py --name-prefix OD-21BNE4- --apply
```

批量升级所有 4.2 寸标签：

```powershell
& $py tools\batch_ota.py --name-prefix OD-42BNE4- --apply
```

指定目标版本（不写 `--target-version` 时自动使用 `build/ota_test` 最新目录）：

```powershell
& $py tools\batch_ota.py --name-prefix OD-21BNE4- --target-version 0.2.23 --apply
```

排除某台（地址或名称前缀可重复传）：

```powershell
& $py tools\batch_ota.py --name-prefix OD-21BNE4- --exclude C4:F2:41:C7:F6:07 --apply
```

常用参数：

| 参数 | 作用 |
|---|---|
| `--apply` | 真正上传；不加就是 dry-run |
| `--target-version <版本>` | 指定目标版本；不写默认使用 `build/ota_test` 最新版本。脚本首行 `target:` 会打印实际使用版本 |
| `--variant auto/i2c0/i2c1` | i2c 变体；`auto` 根据当前 build SHA 推断，推断不了时用 `--default-variant`（默认 i2c1） |
| `--name-prefix` / `--address` | 选择设备；都可重复，建议至少指定一个，避免升级周围所有标签 |
| `--exclude` | 排除某个地址或名称前缀，可重复 |
| `--allow-legacy-bootloader` | 允许 0.2.0–0.2.9 应用继续走 OTA（仍需先确认 bootloader 已修） |
| `--allow-downgrade` | 允许安装比标签当前版本更低的版本 |
| `--no-verify` | 上传后跳过回读版本校验 |

注意：

- **不指定 `--name-prefix` / `--address` 时会选中周围所有可升级的 OpenDisplay 标签**，办公环境慎用。
- **如果脚本首行显示 `target: 0.2.20` 而标签当前已经是 0.2.20，所有标签都会 `SKIP: already at target version`**；要升级到新版本，去掉 `--target-version`（用最新目录）或指定更新的版本，如 `--target-version 0.2.23`。
- dry-run 也会建立一次 BLE 连接；0.2.11+ 标签可能失去断开事件，约 60 秒后才重新广播，连续批量时建议直接 `--apply` 或等待。
- 已经是目标版本或更新的标签会跳过；`0.2.0–0.2.9` 默认跳过，`0.1.x` 不支持 BLE OTA。
- 脚本会在同一条 BLE 连接上完成读版本、上传和回读校验，避免 60 秒看门狗把设备踢掉。
- 批量前先拿一台确认屏幕刷新和电池显示，再扩到多台。

---

## 5. 上位机页面（`toolbox/`）

`墨水屏价签.html`（`index.html` 是同一份副本）单文件、无外部依赖：

- 连接 → 选图 → 自动量化成四色 → 分块上传 → 等刷屏完成；
- **按设备名自动识别型号**：名字含 `42BNE4` → 400×300 / 30,000 B；否则 122×250 / 7,625 B；
- URL 带 `?n=<设备名>` 时（NFC 碰一碰 / 扫启动页二维码），连接时**只列出这一台**；
- 需要 HTTPS 或 localhost（Web Bluetooth 的安全上下文要求）。
- **iPhone / iPad**：Safari 和 iOS 上的浏览器都没有原生 Web Bluetooth；iOS 26 及以上可安装并启用
  beacio / iOSWebBLE 的 Safari 扩展，或使用 Bluefy / WebBLE 等支持 Web Bluetooth 的浏览器；同样需要
  HTTPS 或 localhost。
- **短帧 OTA**：固件 0.2.14+ 支持 20 字节短帧。iOS 打开页面时“短帧 OTA”默认勾选；
  其他平台默认用较快的完整帧，也可手动勾选。0.2.13 及更早固件不支持短帧，需先用 Android/网页
  或 SWD 升级到 0.2.14。

---

## 6. 已知限制

- **无深睡**：两块板都是常开，空闲约 2–3 mA。要省电必须先恢复 retention sleep（数据手册 1.2 µA），
  单纯关广播只省 1%（广播本身才 15–40 µA）。
- **4.2" 不做图片持久化**：一帧 30 KB，塞不进 `0x452000` 的 12 KB 保留区；可选方案是压缩存储或把图片区挪到槽尾。
- **4.2" RAM 余量小**：78.5 / 81.5 KB（96%），再加功能会爆。
- **日历页时间不持久**：`time_valid` 在 RAM，掉电后需上位机重新对时；32k 走内部 RC，约每天漂 40 秒。
- **4.2" 日历布局**是按 400×300 重新排的（表头黑/红底白字、格内小号农历、底部五段含电压），
  2.13" 仍是原来的竖版 250×122 布局。
- NFC（NTAG）只在 2.13" 的 `i2c1` 变体里启用，且与 SWD 复用 GPIO0/1；有调试器时固件会主动跳过 I²C。

---

## 7. 项目结构与目录

克隆后的**仓库根目录就是固件工程根**，`targets/om6626/`、`.toolchain/`、`tools/` 和批处理脚本
都在同一层。开发机上仓库也可能位于 `D:\Seafile\OM6626B\OpenDisplay-OM6626B\`；其上层工作区的
`.toolchain`、`tools`、批处理和文档已合并进本仓库，按仓库根使用即可。

| 路径 | 含义 |
|---|---|
| `targets/om6626/` | 唯一固件工程，`--board 21` / `--board 42` 选择 2.13"/4.2"；`src/` 是共用逻辑与板级源码 |
| `targets/om6626/.deps/` | 拉取的 SDK、uzlib、qrcode；不提交，由构建自动拉取 |
| `targets/om6626/build/board21/`、`board42/` | 各变体编译产物；不提交 |
| `targets/om6626/build/ota_test/` | **已提交的 OTA/合并镜像目录**（0.2.x 历史与当前版本），供刷机、OTA、`tools/batch_ota.py` 和 `docs/ota.md` 使用 |
| `include/` | OpenDisplay BLE 协议结构体、命令码和共享头文件 |
| `tools/` | SWD 刷机/备份/校验/镜像打包、OpenOCD 配置，以及 BLE 工具（`hardware_smoke.py`、`ota_upload.py`、`batch_ota.py`）；另有抓取依赖的 `.sh` 脚本 |
| `.toolchain/` | 构建与前台工具：`build_win.py`、`fetch_deps.py`、`fetch_toolchain.py`、`flash_*.ps1`、`backup_*.ps1`、`probe_connect.ps1` 等；也保留开发过程中的一次性辅助脚本。编译器本身不在这里，见 §3 |
| `.work/` | 本地临时日志、SWD dump、监听器输出；不提交 |
| `.venv/` | 本地 Python 虚拟环境；不提交。依赖清单见 `requirements-dev.txt` |
| `config/` | 板级/设备 profile 与配置 JSON |
| `custom_components/opendisplay_zk/` | Home Assistant 集成；同目录 `opendisplay_zk.zip` 是打包副本 |
| `toolbox/` | 浏览器上位机（Web Bluetooth 单文件页面及测试副本） |
| `tests/` | Python 离线测试：协议、客户端、图像、集成契约、批量 OTA 选择等 |
| `backup/` | 出厂整片镜像、历史变体和 4.2" 备份；包含设备特有的 flash 内容，公开前请确认 |
| `datasheet/` | OM6626 数据手册和文本版 |
| `refs/` | 引脚复用表、硬件设计指南、OM6626A/B 对比等参考资料 |
| `docs/` | OTA、OpenOCD、配置、省电实验记录 |
| `examples/` | 测试图片 |
| `ZKC21B_Clock/` | 独立的 2.13" 时钟/日历固件实验工程，单独构建；`刷机_时钟.cmd` 默认使用它 |
| 根目录 `*.cmd`、`*.ps1` | Windows 一键上传/刷机/备份/探测入口，逐项说明见 §8 |
| 根目录 `*.md` | 本说明、移植总结、刷机指南、逆向笔记等 |
| `dist/`、`captures/`、`dumps/`、`backups/` | 本地生成/备份目录，已忽略 |

## 8. 批处理与脚本入口

所有批处理默认从仓库根运行；脚本已改为使用 `%~dp0`（cmd）或 `$PSScriptRoot`（PowerShell），
不再依赖 `D:\Seafile\OM6626B` 绝对路径。`.toolchain/` 中少量开发期一次性脚本仍保留原开发机路径，
主线入口不受影响。

### 8.1 顶层批处理（`.cmd`）

| 批处理 | 作用 |
|---|---|
| `安装编译工具.cmd` | 下载并校验 xPack arm-none-eabi-gcc 12.3.1-1.2（Windows x64）到 `.toolchain/`；已有安装可跳过 |
| `编译.cmd` | 一键编译：无参数编全部四个变体；`编译.cmd 21` 编 2.13" 两种 i2c；`编译.cmd 21 1` / `42 0` 只编指定变体 |
| `upload.cmd` | 调用 `upload_repo.ps1`，把整个仓库 `git add -A`、提交并推送到 `origin` 的 `main` |
| `UploadToGitHub.cmd` | 备用上传入口，调用 `upload_github.ps1`；可设置提交身份、远端等，支持 `-DryRun` |
| `flash_21.cmd` | 2.13" SWD 刷机；默认 `targets/om6626/build/board21/i2c1`，参数可传镜像目录和 `-Speed` |
| `刷机_21.cmd` | 与 `flash_21.cmd` 相同的 2.13" 入口（中文名副本） |
| `刷机_21_省电.cmd` | 刷 2.13" duty-cycle 省电实验镜像 `board21/i2c1-pm3-duty`；实验用，恢复用 `flash_21.cmd` |
| `刷机_42.cmd` | 4.2" SWD 刷机；默认 `targets/om6626/build/board42/i2c1` |
| `flash_clock.cmd` | 2.13" 快速刷机，默认 OpenDisplay 镜像 `targets/om6626/build/board21/i2c0`；可传自定义镜像目录 |
| `刷机_时钟.cmd` | 刷 2.13" 时钟工程；默认 `ZKC21B_Clock/targets/om6626/build/board21/i2c0` |
| `备份固件.cmd` | ST-Link 整片只读备份；结果位于 `.work/swd-*/before-flash.bin` |
| `备份固件_Pico.cmd` | 与 `备份固件.cmd` 相同，但使用 Pico debugprobe/CMSIS-DAP 配置 |
| `备份固件_42.cmd` | 4.2" 整片 1 MiB 分段备份，可续跑；默认输出 `backup/zk42/factory-1MiB.bin` |
| `探测连接.cmd` | 只读 SWD 探测（init/halt/CPUID/板型），默认 Pico，可传 `-Cfg` 使用 ST-Link |

### 8.2 被批处理调用的 PowerShell

| 脚本 | 作用 |
|---|---|
| `upload_repo.ps1` | `upload.cmd` 的实现；默认把脚本所在目录作为仓库根，提交并推送 |
| `upload_github.ps1` | 备用上传脚本；可配置提交身份、远端/上游、`-IncludeDocs` 复制移植文档到 `docs/port/` |
| `.toolchain/flash_21.ps1` | 2.13" SWD 循环抢连→写入→复位 |
| `.toolchain/flash_42.ps1` | 4.2" SWD 循环抢连→暂停看门狗→写入→复位 |
| `.toolchain/flash_clock.ps1` | 时钟/通用镜像刷机；按 OM26_READY 等待并重试 |
| `.toolchain/flash_retry.ps1` | 逐扇区重试刷机；在每个尝试之间重启 OpenOCD，用于不稳定探针 |
| `.toolchain/flash_pico_debugprobe.ps1` | 等待 Pico 进入 BOOTSEL，复制 `debugprobe_on_pico.uf2` |
| `.toolchain/backup_once.ps1` | 启动 OpenOCD、等待 OM26_READY、运行 `tools/flash.py --backup` 后退出 |
| `.toolchain/backup_42.ps1` | 4.2" 1 MiB 备份，按 64 KiB 分块并保留已下载块以便续跑 |
| `.toolchain/attach_and_backup.ps1` | 在出厂固件关闭 SWD 前抢连并执行只读整片备份 |
| `.toolchain/backup_when_powered.ps1` | 等待目标上电后自动连接并备份 |
| `.toolchain/probe_connect.ps1` | 只读 SWD 探针自检与目标探测 |

### 8.3 常用 Python 入口

| 脚本 | 作用 |
|---|---|
| `.toolchain/build_win.py` | Windows 下无 make/sh 构建固件；`--board 21/42 --i2c 0/1` |
| `.toolchain/fetch_deps.py` | 拉取并校验 SDK/uzlib/qrcode；`build_win.py` 缺依赖时会自动调用 |
| `.toolchain/fetch_toolchain.py` | 下载并校验 xPack GCC 12.3.1-1.2 到 `.toolchain/` |
| `.toolchain/reset_target.py` | 通过 OpenOCD 复位目标 |
| `flash_win.py` | Windows 上运行 `tools/flash.py` 的兼容启动器 |
| `tools/flash.py` | SWD 检查、备份、写入、校验（OpenOCD；板型/看门狗/扇区校验） |
| `tools/ota_upload.py` | 单台 BLE OTA 上传 |
| `tools/batch_ota.py` | 批量 BLE 升级：按型号/版本选择镜像、跳过旧 bootloader、可选 dry-run/校验 |
| `tools/hardware_smoke.py` | 无 HA 的 BLE 硬件冒烟测试 |
| `tools/image_bundle.py`、`tools/verify_image.py`、`tools/package_release.py` | 镜像打包、校验和 GitHub Release 打包 |

## 9. 致谢

- **OpenDisplay**：协议与固件框架（GPL-3.0）
- **OnMicro**：OM6626 SDK（BSD-3）
- **FreeInk / zxcirr**：OM6626 上的板级参考
