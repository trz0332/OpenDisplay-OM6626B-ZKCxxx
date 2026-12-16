# ZKC21B-NAE4（OM6626B）OpenDisplay 移植总结

> 目标：把 OpenDisplay 固件移植到 ZKONG **ZKC21B-NAE4** 电子价签（OM6626B + 122×250 四色墨水屏），

> 并打通 SWD 刷机、整片备份、屏幕显示链路。

> 结果：**屏幕已正常驱动（文字/二维码/四色条/整屏刷新），SWD 刷机与备份可用**；BLE 传图待最终验证。
---

## 1. MCU：OnMicro OM6626B

| 类别 | 参数 |
|---|---|
| 内核 | ARM Cortex-M4F，最高 **64 MHz**（32 MHz 晶振/RC 倍频），8 KB 2-way I-Cache |
| 存储 | **1 MB 片内 SFlash** + **80 KB SRAM** + **256-bit EFUSE** |
| 无线 | **BLE 5.3**（1M/2M PHY，支持 Mesh、OTA）+ 私有 **2.4 GHz**（25 kbps–2 Mbps 可配） |
| 射频 | 灵敏度 −99 dBm@1M / −96 dBm@2M；TX −30 ~ +8 dBm（芯片 max +10 dBm）；RSSI 1 dB；AGC |
| 功耗 | RX 3.4 mA；TX 4.2 mA@0 dBm；睡眠 **1.2 µA**（16 KB RAM retention + 32K RC）；CPU while(1)@64M 2.17 mA |
| 电源 | 单电源 **1.71–3.6 V**；内置 DCDC BUCK（10 µH + 4.7~10 µF）或 LDO 模式（默认 LDO） |
| 复位 | POR 释放 1.5 V / 复位 1.45 V；BOR 1.65/1.63 V；可选 power-fail 比较器 1.8–2.5 V |
| 时钟 | 32 MHz 晶振/RC、32.768 kHz 晶振/RC（RC ±500 ppm） |
| 外设 | 25 GPIO、2×UART、1×I2C（仅主机）、2×SPI、8 通道 12-bit GPADC、3×16bit Timer、32bit RTC、LETimer、WDT、AES-128/256、TRNG |
| 封装 | **QFN32 4×4 mm，0.4 mm pitch；EPAD = Pin33（唯一的 GND）** |
| 温度 | −40 ~ +85 ℃ |
| 调试/下载 | **SWD 两线**（GPIO0/1）；ROM **UART ISP**：BOOT(GPIO4) 上电为低 + UART(GPIO5/6) |

### Flash 布局（本项目相关）

```

0x00400000 – 0x00403FFF   boot + CPFT 出厂校准区（16 KB，刷机时不动）
0x00404000 – …            应用区（OpenDisplay 固件，链接上限 324 KB；
                          但仓库的 SRAM 写入器只支持到 0x0042E000 = 168 KB）
0x004A7000                板型/显示 profile（型号串 + 引脚描述）

```

---

## 2. 板级信息

| 项目 | 内容 |
|---|---|
| 型号 | **ZKONG ZKC21B-NAE4**（PCB 丝印 `ZK_EL_OM26V/26SM/26SF_V1.3`） |
| 屏幕 | **122 × 250**，四色（黑/白/黄/红），2 bit/像素，JD79661 兼容控制器 |
| NFC | **NT3H1201**（NFC Forum Type 2 Tag，I²C 地址 `0x55`），板载天线 |
| 指示灯 | RGB LED（PWM，低有效） |
| 出厂固件 | OMBLE2 2.4.7607，BLE 设备名 **`ODC7F607`**（= MAC 后 6 位） |
| 出厂 profile | `0x4A7000`：`0x000006B2, 0, 0x0F10FF16, 0x07031415, 0x0B, "ZKC2","1B-N","AE4"` |

> 原厂固件内只有 **152×296 / 128×296 / 104×212** 三组分辨率常量，没有 122×250 —— 说明它用另一套面板参数，这也是后来所有显示问题的背景。
---

## 3. GPIO 与外设映射（板级固定）

| 功能 | GPIO | QFN32 引脚 | 说明 |
|---|---|---|---|
| EPD CS | **22** | 10 | SPI1，mode 0，CS 低有效 |
| EPD SCLK | **15** | 28 | SPI1，8 MHz |
| EPD MOSI | **21** | 11 | SPI1 |
| EPD DC | **20** | 17 | 0=命令，1=数据 |
| EPD RESET | **16** | 23 | 低有效 |
| EPD BUSY | **3** | 2 | 低=忙，高=空闲 |
| EPD EN | **7** | 32 | 高有效（面板电源使能） |
| RGB LED R/G/B | **4 / 18 / 17** | 14 / 19 / 22 | PWM（Timer0），低有效；**GPIO4 同时是 BOOT** |
| NFC I²C SCL/SDA | **0 / 1** | 16 / 15 | 100 kHz，与 **SWD 复用**；建议 4.7 kΩ 上拉 |
| NFC NTAG 使能 | **19** | 18 | NT3H1201 电源/使能 |
| **SWCLK** | **0** | 16 | 与 NFC SCL 复用 |
| **SWDIO** | **1** | 15 | 与 NFC SDA 复用 |
| **BOOT** | **4** | 14 | **上电瞬间为低 → 进 ROM ISP**；复用时外部不可下拉 |
| UART TX / RX | **5 / 6** | 13 / 12 | ROM ISP 串口，建议保留 |
| MCU RESET | **13** | 6 | 默认是普通 GPIO，需软件配置；低有效，>0.1 ms |
---

## 4. 显示子系统（本项目核心）

### 4.1 参数（最终确定）

| 参数 | 值 | 含义 |
|---|---|---|
| `OD_WIDTH` | **122** | 可见列数 |
| `OD_HEIGHT` | **250** | 可见行数 |
| `OD_STRIDE` | **128** | 控制器 RAM 行宽（像素），即每行 **32 字节** |
| `OD_IMAGE_BYTES` | **7,625** | 上位机帧：122×250÷4，行**连续**打包 |
| `OD_PANEL_BYTES` | **8,000** | 送屏缓冲：32 字节/行 × 250 行 |
| 颜色编码 | 2 bit/像素，MSB 优先 | 0=黑、1=白、2=黄、3=红 |

### 4.2 初始化命令（JD79661 兼容）

```c

{0x4d,1,{0x78}}, {0x00,2,{0x0f,0x29}}, {0x01,2,{0x07,0x00}},
{0x03,3,{0x10,0x54,0x44}}, {0x06,7,{0x0f,0x0a,0x2f,0x25,0x22,0x2e,0x21}},
{0x50,1,{0x37}}, {0x60,2,{0x02,0x02}},
{0x61,4,{OD_STRIDE_HI, OD_STRIDE_LO, OD_HEIGHT_HI, OD_HEIGHT_LO}},  // → 128, 250
{0xe7,1,{0x1c}}, {0xe3,1,{0x22}}, {0xb4,1,{0xd0}}, {0xb5,1,{0x03}},
{0xe9,1,{0x01}}, {0x30,1,{0x08}}

```

> **`0x61` 必须发 128（控制器 RAM 宽度），不是 122**。发 122 会让控制器按 122 解析行，而实际数据是 32 字节/行 → 每行错位。

### 4.3 刷新流程

```

上电 → RESET(高100ms/低10ms/高20ms) → 等待 BUSY 就绪
→ 发初始化表 → 0x10（开始写 RAM）
→ 逐 256 字节送 8,000 字节面板数据
→ 0x04（电源开）→ 0x12（显示刷新）→ 等待 BUSY → 0x02（掉电）
→ 0x07 + 0xA5（面板睡眠）

```

### 4.4 上位机帧 → 面板帧的重打包
`protocol.c` 的 `repack_panel_frame()` 负责把 7,625 字节连续帧展开成 8,000 字节面板格式：

```c

for row in 0..249:
  for col in 0..121:
    src_bit = (row*122 + col) * 2
    dst_bit = (row*128 + col) * 2
    copy 2 bits, MSB 优先
// 每行末尾 6 个像素位保持白色（0x55 背景）

```

---

## 5. BLE 接口

| 项目 | 内容 |
|---|---|
| 设备名 | 当前固件固定 **`OD-ZKC21B`**（广播的 scan response 里） |
| 服务/特征 | 16-bit **`0x2446`**；一条特征支持 write / write-without-response / notify + CCCD |
| 广播包 | Flags + **16 字节 MSD**（company id `0x2446`）+ 16-bit 服务 UUID 列表 `0x2446` |
| 扫描响应 | 设备名（类型 0x09） |
| 传图协议 | `DIRECT_WRITE` / `PIPE_WRITE`（窗口 1）；数据支持 **RAW** 与 **zlib**；DIRECT 每块 230 B（MTU ≥235），PIPE 在 MTU 23 下也可用 |
| 断线行为 | 传图完成/失败通过 notify 返回；PIPE 模式有 SACK/重传 |

> ⚠️ OpenDisplay 的网页 Toolbox 用 **名字前缀** 过滤，且生态默认设备名是 **`OD` + MAC 后 6 位**（本机为 `ODC7F607`）。我们的固件叫 `OD-ZKC21B`，所以 `?device=ODC7F607` 的链接匹配不到。要兼容官方 Toolbox，需要把名字改成 `ODxxxxxx` 并放进主广播包。
---

## 6. NFC（旁路，不传图）

- 芯片 **NT3H1201**，I²C 地址 `0x55`，100 kHz，走 GPIO0/1（与 SWD 复用）。

- 命令 `0x0083`：读/写 NDEF；写只覆盖前导 TLV，**保留标签其它数据**；读回受 MTU 与 94 字节上限约束。

- `I2C=1` 变体启用 NFC；`I2C=0` 不启用，SWD 常驻。
---

## 7. 移植改动清单

| 文件 | 改动 |
|---|---|
| `targets/om6626/src/od_port.h` | `OD_WIDTH=122`、`OD_HEIGHT=250`、`OD_STRIDE=128`、`OD_IMAGE_BYTES=7625`、`OD_PANEL_BYTES=8000`；版本号 |
| `targets/om6626/src/panel.c` | `0x61` 用 `OD_STRIDE`；送屏长度改用 **`OD_PANEL_BYTES`**（关键修复，见坑 3） |
| `targets/om6626/src/boot.c` | 开机画面按 122×250 重排；`fill()` 按 `OD_STRIDE` 寻址；二维码位置参数化 |
| `targets/om6626/src/protocol.c` | 新增 `panel_frame[8000]` 与 `repack_panel_frame()`；刷新与开机画面都改走面板缓冲 |
| `tools/flash.py` | 6 处刷机补丁（见第 10 节） |
| `.toolchain/apply-profile-zkc21b.tcl` | 免型号检查的调试 profile（仓库自带的 `apply-profile.tcl` 已改成认 ZKC21B 板型，这个只做兜底） |
---

## 8. 构建

- 工具链：**xPack GNU Arm Embedded GCC 12.3.1-1.2**（放在 `D:\Tools\`，不放进 Seafile 同步目录）

- 依赖：FreeInk SDK `8c6818d`、uzlib `2cd03db`、qrcode `8cf27e2`（`fetch_deps.py` 按 SHA-256 校验）

- 构建脚本：`.toolchain\build_win.py`（复刻 Makefile，不需要 make/sh）

```powershell

cd D:\Seafile\OM6626B\.toolchain
python fetch_deps.py          # 需要时
python build_win.py --i2c 1   # I2C=1 带 NFC；I2C=0 不带

```

产物：`OpenDisplay-OM6626B\targets\om6626\build\i2c1\`（bin/hex/elf/map/ram-flash.bin/SHA256SUMS）。构建**可复现**（同源码两次编译 SHA 一致）。
---

## 9. 刷机

### 9.1 接线

**CMSIS-DAP（Pico debugprobe，推荐）**

| Pico | 板子 |
|---|---|
| GP2 (Pin4) | SWC（SWCLK，GPIO0） |
| GP3 (Pin5) | SWD（SWDIO，GPIO1） |
| GND (Pin3) | GND |
| 3V3 (Pin36) | VCC（可选供电） |

**ST-Link V2**：`CLK→SWC`、`SWD→SWD`、`GND→GND`、`VCC→VCC`（RST/SWO 不接）。

### 9.2 进入可刷机状态

- 若当前固件**没有占用 SWD**：直接连即可；

- 若固件把 GPIO0/1 复用（NFC/原厂固件）：**BOOT 焊盘接 GND → 拔插 USB 上电**，芯片进 ROM ISP，此时 SWD 稳定；

- 刷完：**断开 BOOT** → 重新上电。

### 9.3 刷机（一键脚本，推荐）
所有固件共用同一个脚本，只是镜像目录不同。移植固件需先构建一次：
`cd .toolchain && python build_win.py --i2c 0`，产物在 `OpenDisplay-OM6626B\targets\om6626\build\i2c0\`。

```bat

:: 刷 OpenDisplay 移植固件（最新：传图 + 日历 + 对时 + NVDS 存图）
D:\Seafile\OM6626B\flash_clock.cmd "D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\i2c0"
:: 刷 ZKC21B 时钟固件（中文界面 / 农历 / 节气 / BLE 对时）
D:\Seafile\OM6626B\flash_clock.cmd

```

脚本流程：结束残留 openocd → 启动监听（cmsisdap + 免型号检查的 `apply-profile-zkc21b.tcl`）→
等待 `OM26_READY` → `flash_win.py --write`（`OD_SKIP_BACKUP=2`）→ 复位目标 → 关闭 openocd；
失败自动重试 5 次。

**怎么确认刷进去的是哪个固件**

| 固件 | 镜像目录 | 广播服务 UUID | 开机画面 |
|---|---|---|---|
| OpenDisplay 移植固件（最新，含日历/NVDS） | `OpenDisplay-OM6626B\targets\om6626\build\i2c0` | **`0x2446`**（含 `0x00A0` 对时、`0x00A2` 页面切换） | 日历页 / 图片页 |
| ZKC21B 时钟固件 | `ZKC21B_Clock\targets\om6626\build\i2c0` | **`0x1805`**（标准 CTS 时间服务） | 中文：`--:--` / `农历…` |
电脑上直接扫一下就能判断：

```python

# 打印 ODC7F607 广播里的服务 UUID：2446 = 移植固件，1805 = 时钟固件
python -c "import asyncio;from bleak import BleakScanner;print(asyncio.run(BleakScanner.discover(timeout=8,return_adv=True)))"

```

> 旧文档里“两个终端分别执行 openocd / flash_win.py”的写法容易失败：

> PowerShell 中 `-c "bindto 127.0.0.1"` 这类带空格参数经 `Start-Process` 传递会被拆开（OpenOCD 报

> `Unexpected command line argument: 127.0.0.1` 后退出，随后 `flash_win.py` 报 `WinError 10061`），

> 多行反引号复制到终端也常被换行破坏。现在统一用 `flash_clock.cmd`。
手动方式（了解原理时用）：

```bat

taskkill /IM openocd.exe /F
start "om26" /min openocd -f "D:\Seafile\OM6626B\OpenDisplay-OM6626B\tools\openocd\cmsisdap.cfg" ^
  -f "D:\Seafile\OM6626B\OpenDisplay-OM6626B\tools\openocd\hold.tcl" ^
  -f "D:\Seafile\OM6626B\OpenDisplay-OM6626B\tools\openocd\om26-debug-profile.tcl" ^
  -c "bindto 127.0.0.1" -c "tcl port 6666" -c "telnet port disabled" -c "gdb port disabled" ^
  -c "set om26_uart keep" -c "adapter speed 1000" -c "init" ^
  -f "D:\Seafile\OM6626B\.toolchain\apply-profile-zkc21b.tcl"
ping -n 9 127.0.0.1 >nul
set OD_SKIP_BACKUP=2
python "D:\Seafile\OM6626B\flash_win.py" --image-dir "D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\i2c0" --write
python "D:\Seafile\OM6626B\.toolchain\reset_target.py"

```

### 9.4 注意事项

1. **Windows 上不能用仓库原版 `tools/flash.py`**（依赖 Unix `fcntl`），要用 `flash_win.py`；

2. 仓库自带的 `apply-profile.tcl` 现在也认 `ZKC21B-NAE4` 板型（早期版本只认 ZKC26B，当时必须用 `.toolchain/apply-profile-zkc21b.tcl` 绕过）；

3. **看门狗**：长时间操作会被复位打断 → `flash.py` 已改成每扇区前重新写暂停键 `0x6666`；

4. **不要依赖回读校验**（`OD_SKIP_BACKUP=2` 会跳过），用**版本号变化**确认刷入；

5. **e-paper 断电后保留旧画面**——“屏幕没变”不等于“没刷进去”，一定要看 FW 版本号；

6. 写入顺序：先数据扇区、**向量扇区最后写**；中途掉电一般仍可重刷；

7. 写入器上限 **0x0042E000**（应用 ≤168 KB），超了要改 `ram-flash.c` 或换写入方式；

8. 刷机前先备份（`backup\ZKC21B-NAE4_factory_1MiB.bin`），恢复用 `backup\variants\factory_restore`。
---

## 10. `tools/flash.py` 的七处补丁

1. `reg xPSR` → `reg xpsr`（OpenOCD 0.12 寄存器名小写）；

2. 进 RAM loader 前强制 `halt`（避免 `reg msp ERROR`）；

3. 用轮询 DHCSR 的 S_HALT 替代 `wait_halt`（loader 可能抢在监听前 halt）；

4. `check_board` 接受 `ZKC21B-NAE4`（否则写操作被型号检查拦截）；

5. `OD_SKIP_BACKUP=1/2`：跳过 1 MiB 全片备份 / 连旧应用区都不读（只写非 0xFF 扇区）；

6. 每个扇区前重新写看门狗暂停键（`om26_profile_wdt_key 0x6666`）。

7. （2026-12-11 补）`check_board()` 的 `if (...)` 少了冒号——`239f6f4` 把板型从 `ZKC26B-NAE4`
   改成 `ZKC21B-NAE4` 时漏的，导致 `--check/--write/--verify` 直接 `SyntaxError`。已补。

---

## 11. 踩坑清单（按代价排序）

| # | 现象 | 根因 | 解决 |
|---|---|---|---|
| 1 | 画面斜移、越往下越歪 | 122 不能被 4 整除：上位机 30.5 B/行，控制器 32 B/行 | 拆成“主机帧 7625”+“面板帧 8000”，逐像素重打包 |
| 2 | 改步长后仍斜/黑 | `0x61` 分辨率寄存器还发 122 | `0x61` 必须发 **128,250** |
| 3 | 左边一条噪点带 + 每行少一个字 | 重构后 `panel.c` 仍按 `OD_IMAGE_BYTES`(7625) 送屏，只送了 238 行 | 送屏长度改用 **`OD_PANEL_BYTES`(8000)** |
| 4 | 刷机中途 `failed to read memory at 0x2001xxxx` | 看门狗暂停窗口在 loader 运行时到期 | 每扇区重新写暂停键 |
| 5 | `reg xPSR not found` | OpenOCD 0.12 寄存器名小写 | 改 `xpsr` |
| 6 | `Board profile does not match ZKC21B-NAE4` | 仓库 tcl/flash 只认 ZKC21B | 免型号检查的 tcl + flash.py 补丁 |
| 7 | 换版本但屏幕不变 | e-paper 保留旧画面 / 或固件没跑起来 | 用 **FW 版本号**判断是否真的刷新 |
| 8 | 原厂固件下连不上 SWD | 固件把 GPIO0/1 复用成 NFC I²C | BOOT 接 GND 上电进 ISP 再刷 |
| 9 | OpenOCD 0.12 拒绝 `hla_swd` | 新版把 HLA 拆成独立驱动 | 用 `swd`（dapdirect）或 CMSIS-DAP |
| 10 | 网页 Toolbox 搜不到设备 | 页面按名字前缀过滤，生态默认名是 `OD`+MAC | 手动清空前缀，或把固件名改成 `ODxxxxxx` |
---

## 12. 版本与产物

| 版本/目录 | 说明 |
|---|---|
| `backup\ZKC21B-NAE4_factory_1MiB.bin` | 出厂整片备份（SHA-256 `7ceacce3…`） |
| `backup\variants\factory_restore` | 出厂应用段还原包（可直接 `--write`） |
| `backup\variants\104x212` / `calib104` | 分辨率排查用 |
| `backup\variants\122x250_hres128` | 首次验证成功的测试图（`0x61=128`） |
| `backup\variants\122x250_final` | 正式画面首版（含 panel 流长度 bug） |
| `backup\variants\122x250_v11` | **当前版本 v0.1.11**：修复送屏长度、画面完整 |
| `backup\variants\zkc21b_port.patch` | 全部源码/工具改动 diff |
| `.toolchain\*` | 构建/刷机脚本（`build_win.py`、`fetch_deps.py`、`flash_retry.ps1`、`backup_once.ps1`、`apply-profile-zkc21b.tcl`） |
---

## 13. 遗留与后续

1. **BLE 传图实测**：用 OpenDisplay Toolbox 上传 122×250 图片，验证 `repack_panel_frame()`；

2. **设备名适配**：改为 `OD`+MAC（如 `ODC7F607`）并放进主广播包，兼容官方 Toolbox 的 `?device=` 链接；

3. 可选：反汇编原厂固件，提取其面板初始化参数，进一步对齐原厂行为；

4. 可选：把 `OD_X_OFFSET` 等实验参数清理掉，出干净的上游 patch。
---

## 14. 扩展：日历页 / 对时 / 图片持久化（2026-12-08）
在移植固件（OpenDisplay）基础上追加，未改动移植原有的传图链路。

### 14.1 新增 BLE 命令

| 命令 | 载荷 | 作用 |
|---|---|---|
| `0x00A0` | 10 字节（年 LE16、月、日、时、分、秒、星期、0、0） | 设置时间 |
| `0x00A2` | 1 字节：`0`=图片、`1`=日历、`2`=校准尺 | 切换页面 |
| `0x00A3`（未实现） | — | 预留（电量/状态） |
实现位置：`protocol.c` 的 `od_receive()`；日历渲染在 `cal_page.c`。

### 14.2 日历页

- 屏幕坐标 250×122：左侧 7 列 × 6 行月历，右侧 74 px 信息栏；

- 表头 `日一二三四五六`，周末红底白字；今天红底白字；

- 右栏：`2026年` / `12月8日` / 农历（如 `十月三十`）/ `49周` / 电压行；

- 竖线 + 4 条横线分隔；

- 中文用 19 字子集点阵（`cjk_cal.h`，字符：日一二三四五六 年月农历周廿初十冬腊闰正）；

- 农历数据来自 `calendar.c` + `calendar_data.h`（1900–2099，约 1 KB）。

**踩坑**：字库生成时用 16×16 画布直接绘制会把底部笔画裁掉，必须先在 24×24 居中绘制再裁 16×16（`anchor="mm"`）。

**周数**：必须用 ISO 8601（周一为周首、取本周四计算），早期公式直接算 `(day/7)+1` 得到 `03` 这种错误值。

### 14.3 图片持久化（2026-12-11 改为专用 flash 扇区）

- 传图完成后 `od_image_save()` 把图片写进**应用区末尾保留的专用扇区**：
  `0x452000..0x454FFF`（12 KB，只用前 2 个扇区）。
  布局：`u32 magic('ODIM') | u32 length | u32 crc32 | u32 0` + 7625 字节图像。

- 写入用 ROM 的 `drv_sf_erase_sector()` / `drv_sf_write()`（`OM_SF` + `DRV_SFS_IFLASH`），
  擦扇区→写头→写图，整段关中断（约 100–200 ms）。

- **开机 `od_image_load()` 命中就显示上次的图**，没有才画二维码启动页（`main.c`）；
  以前这个调用丢了，所以“存了也不显示”。

- 同一张图重复上传不重复擦写（用 RAM 里的 CRC 缓存判断；刚写完立刻 XIP 回读可能拿到
  旧数据，不能靠读 flash 比较）。

- 切回图片模式（`0x00A2 [0]`）会重绘 RAM 中的最后一张图。

**为什么不再用 NVDS**：`nvds_put` 写 7625 字节会重排扇区、把 BLE 地址记录挤掉，
导致设备名每次重启都变。现在图片区和 NVDS（`0x4F0000`）、boot/CPFT（`0x400000..0x404000`）
完全不重叠；为了给它腾地方，应用区从 324 KB 缩到 **312 KB**（`0x404000..0x451FFF`），
链接脚本、`verify_image.py`、`image_bundle.py`、`ram-flash.c` 都已同步。

### 14.4 零点刷新调度

```

对时完成 → 计算距零点秒数 → evt_timer 单次定时（一段最长 17 h）
每次唤醒 → 比较日期是否变化 → 变了就重绘日历 → 再设下一个零点

```

- `evt_timer` 的上限是 `PMU_TIMER_MAX_TICK/2-1`（32 位 @32768 Hz ≈ **18.2 h**），
  所以一段最多 17 h（`CAL_MAX_STEP_S = 61200`）。**每天只醒 1–2 次**；
  改之前是按 1 小时分段，每天醒 24 次（纯浪费）。

- 最后一段精确等于“距零点的秒数”，所以零点刷新是准的，不会被分段带偏。

- 面板正忙（刷新中）时会让出这一拍，下一次唤醒再补；最多晚一段，不会漏。

### 14.4.1 已知的时间精度问题（未改）

- 32k 时钟用的是内部 **RC**（`board_init` 里 `drv_pmu_select_32k(PMU_32K_SEL_RC)`），
  典型 ±500 ppm ≈ **每天漂 40 秒**；`cal_epoch()` 没有 ppm 修正。想准需要
  切到 32.768 kHz 晶振或按实测 ppm 修正 `cal_epoch`（`.toolchain` 里有
  `add_ppm.py` 这类脚本可参考）——这块板有没有贴 32k 晶振要确认。

### 14.5 电池电压：Pin30（GPIO12/ADC06）直连 VCC（2026-12-10 实测修正）

**硬件（万用表实测）**：Pin30 = GPIO12/ADC06，板上直接接 **VCC**，只挂一颗对地电容，

**没有外部分压**。所以电压采样点就是 GPIO12 这一路 GPADC。

**实测标定（本板，SWD 直读 + 万用表对照）**

| 项目 | 值 |
|---|---|
| VCC（万用表，CR2032） | **3.00 V** |
| `GPADC.CH_0_DATA`（GPIO12 通道，已稳） | `0x3390` = 13200（另一次 13224） |
| `GPADC.CH_0_DATA`（内部 VBAT 通道） | 同样是 13224（Pin30 == VCC，两路测同一节点 → 通路正常） |
| `GPADC.ADC_DBG0` | `0x00010009`：`CH_ID_SMP=9`（GPIO12）、`DATA_RDY_VECT` 置的是 **bit9** |
| 换算 | **13224 码 = 3000 mV → 0.2269 mV/码**（满量程 65536 ≈ 14.9 V） |
固件换算（`cal_page.c`）：

```c

mv = raw * 3000 / 13224;      /* VBAT_MV_NUM / VBAT_MV_DEN */

```

3.3 V 供电时应读到 raw ≈ 14520 → 3294 mV。

**寄存器/通道行为（实测结论）**

- 数据**按序列槽位**写：单通道转换的结果落在 `CH_0_DATA`（`0x400A2020`）；
  `ADC_DBG0.CH_ID_SMP` 和 `DATA_RDY_VECT` 用的却是**通道号**（GPIO12 → bit9）。
  所以“读 CH_0”本身没错，但只靠 CH_0 判断新鲜度不可靠，固件现在两者交叉确认；

- `CHx_DATA` 是 16 位、低 4 位是小数（12 位码 = `raw >> 4`）；

- `ADC_CFG0 = 0x431`（`EN_SCALE`=1）、`ADC_CFG2 = 0x2401`（`SEQ_VECT`=bit9）、
  `CALI_CFG = 0x80000000`、`DAIF.PD_CFG0 = 0x0100FEDF`（bit21 `CALI_EN_VBAT`=0）。

**之前一直显示错的四个原因**

1. **ADC 上电后没有等稳**：`drv_adc_init()` 之后立刻采样，头几十毫秒读到的值明显偏低，
   而旧固件**只在开机采一次**，于是整个使用周期显示的都是这个错值（永远不变）。
   现在先等 100 ms，再丢前 4 次转换、取 8 次中位数。

2. **换算系数是凑的**：旧代码 `code12 * 3600 * 209 / (2048*100)` 只在 3.3 V 附近近似成立；
   现在用万用表标定的单一线性系数。

3. **`drv_adc_read()` 返回的 mV 不能用**：它按 `raw * 1000 / 2048` 换算，和实测差 ~2.2 倍，
   只能拿它触发转换，raw→mV 自己算。

4. **`DAIF.PD_CFG0` bit21 `CALI_EN_VBAT` 复位后是 1**：会把 ADC 输入切到内部基准，
   读到一个与电压无关的固定值，必须清 0。
另外补了 pad 配置：`drv_pin_init()` 把 pad12 设成 `PINMUX_PAD12_INPUT_MODE_CFG` +
`PMU_PIN_MODE_FLOAT`（只写 pinmux 不设高阻，输入会被拉偏）。

**采样节奏**：开机一次 + 主循环每 30 s 重采（`cal_battery_poll()`，供 BLE MSD 用）；
日历页只在重绘时刷新，所以屏幕上的电压不是实时的。

**兜底**：GPIO12 若读到低于 1.68 V（芯片显然在跑 ⇒ 这一路没采对），自动切到内部
`ADC_CH_VBAT` 通道（原厂固件用的就是这一路）。

**调试**：把 `cal_page.c` 的 `CAL_VBAT_DEBUG_RAW` 改成 1，日历页显示 `2.99V 3390`
（电压 + 原始码值）；确认后改回 0。

#### 单点校准
若换了板子/芯片，与万用表有固定比例偏差，改 `VBAT_MV_NUM`/`VBAT_MV_DEN` 或
`VBAT_TRIM_PM`（千分比，默认 1000）：

```c

#define VBAT_TRIM_PM   1000u    /* 显示 3.20 V、万用表 3.30 V → 改成 1031 */

```

#### 诊断用的全局变量（SWD/gdb 可读）

| 变量 | 含义 |
|---|---|
| `vbat_boot_code` | 本次采样的 16 位原始码值（中位数） |
| `vbat_boot_mv` | 换算出的电压（mV） |
| `vbat_boot_ch0` / `vbat_boot_ch9` | CH_0 / CH_9 数据寄存器快照（实际数据在 CH_0） |
| `vbat_boot_dbg0` | `ADC_DBG0`（`DATA_RDY_VECT`、`CH_ID_SMP`） |
| `vbat_boot_cfg0` / `vbat_boot_cfg2` / `vbat_boot_daif` | ADC/DAIF 配置快照 |
| `vbat_use_alt` | 是否已切到内部 VBAT 通道 |

### 14.5.1 旧记录（内部 VBAT 通道 + 各种经验系数，已作废）
早期结论是“内部 `ADC_CH_VBAT` 通道可用、不需要外部分压”，并在 `DAIF.PD_CFG0`
把 bit21 `CALI_EN_VBAT` 置 1 后从 `CH_0_DATA` 读到 32440，用
`mv = raw * 3300 / 32768` 得到 3.27 V，误以为打通了；后来又试过 `1/2.28`、`1/2.47`、
`1/2.69`、“+300 mV 偏移”等一串凑出来的系数。
事实是：`CALI_EN_VBAT=1` 时读到的是内部基准的码值（与电池电压无关），而 3.3 V / 3.0 V
两点的实测标定给出的系数是 **0.2269 mV/码**，不是 3300/32768（0.1007）。上面 14.5 是
最终结论，旧的凑法不要再用了。
下面这段旧代码保留仅作对照：

```c

/* 旧（错）写法 */
*(volatile uint32_t *)0x400A0000u =
    (*(volatile uint32_t *)0x400A0000u & ~(1u << 5)) | (1u << 21);   /* 切到内部基准 */
uint32_t raw = ((volatile uint32_t *)0x400A2000u)[0x20 / 4];          /* 没等稳就采 */

```

> `drv_adc.c` 的 VBAT 分支里曾加过一行标称系数兜底，已经不需要，可还原成 SDK 原始代码

> （本项目自己做 raw→mV 换算，不经过它）。

#### 14.5.2 刷机注意：板型是 ZKC21B-NAE4
这台设备的板型字串是 **`ZKC21B-NAE4`**（`0x004A7000`：word0=`0x6B2`、word6=`0x4E2D4231`）。
仓库自带的 `tools/openocd/apply-profile.tcl` **已经改成匹配这个板型**，可以直接用；
早期版本只认 `ZKC26B-NAE4`，那时才需要 `.toolchain/apply-profile-zkc21b.tcl`（跳过型号校验）：

```

openocd -f tools/openocd/cmsisdap.cfg -f tools/openocd/hold.tcl \
  -f tools/openocd/om26-debug-profile.tcl -c "bindto 127.0.0.1" -c "tcl_port 6666" \
  -c "telnet_port disabled" -c "gdb_port disabled" -c "set om26_uart keep" \
  -c "adapter speed 1000" -c init -f tools/openocd/apply-profile.tcl

# 另开一个终端：
python flash_win.py --image-dir ...\build\i2c0 --write --reset

```

`flash.py` 自己的 `check_board()` 已允许 `ZKC21B-NAE4`，所以只有 OpenOCD 那个 tcl 需要换。

### 14.6 本地网页工具箱
`D:\Seafile\OM6626B\toolbox\index.html`（本地 http 服务）：

- 连接/固件版本/对时/日历/图片模式切换；

- 图片：适配、旋转、10 种抖动、亮度/对比度/饱和度、四色预览（按设备方向映射）；

- 文字：字体/字号/自动缩放换行/颜色/对齐/横排竖排 → 生成图片 → 上传；

- LED：R/G/B + 亮度 + 常亮/闪烁/关闭（`0x0073`）；

- 上传：`0x0070/0x0071/0x0072`，每块等 ACK，等 `0x73` 刷新完成。

**镜像问题**：固件把屏幕 x 映射为 `图[249-x]`，预览与文字排版都按这个公式做，否则会左右镜像。

### 14.7 固件体积 / flash 分区 / 写入器范围

| 区域 | 地址 | 说明 |
|---|---|---|
| boot + CPFT | `0x400000..0x403FFF` | 出厂区，写入器 `FIRST_SECTOR` 保护，不写 |
| 应用区 | `0x404000..0x451FFF` | **312 KB**（原 324 KB，末尾 12 KB 让给图片存储） |
| 图片存储 | `0x452000..0x454FFF` | 12 KB，`od_image_save()` 写入，用前 2 个扇区 |
| 板型描述 | `0x4A7000` | `ZKC21B-NAE4` + 屏幕参数 |
| NVDS | `0x4F0000` | BLE 地址等，与图片互不影响 |

- `i2c0`（无 NFC）：**171,032 B**；`i2c1`（带 NFC）：**174,424 B**；

- 写入器窗口：`tools/ram-flash.c` 的 `END_SECTOR = 0x52000` 与 `image_bundle.py` 的
  `WRITER_END = 0x00452000` 对齐到应用区末端 —— 原来是自设的 `0x2E000`（168 KB），
  2026-12-11 放开到应用区，i2c1 才能刷；现在又收回到 `0x452000`，避免刷机误擦图片。

- 两个刷机工具的误报也已修好：
  1. `flash.py` 末尾的“全片回读比对”会读到 flash 读缓冲里的陈旧 32 字节，好镜像被判失败
     并跳过 `--reset` —— 现在只警告（逐扇区 loader 校验才是权威）；
  2. `--reset` 后 OpenOCD 只报 `state=reset`（本目标只有 core reset），原来“必须 running”
     会失败 —— 现在读 `DHCSR.S_HALT` 判断内核是否真的在跑。

### 14.8 BLE 身份 / 广播（与原版对齐）与电压采样位置

#### 14.8.1 广播包结构：恢复原版
原版 `ble.c` 的布局：

```

广播包 (adv, 25 B): Flags(3) + 16B MSD + 服务 UUID 0x2446(4)
扫描响应 (scan):    设备名

```

调试期间曾把名字挪进广播包、MSD 挪到 scan response，导致 **Home Assistant / py-opendisplay
按 MSD 过滤时扫不到设备**。现已恢复原版布局：

- MSD 在广播包里，每次广播前 `memcpy(advertisement + 5, &msd, 16)`；

- 设备名在 scan response；

- 广播间隔 **800 × 0.625 ms = 0.5 s**（`prim_intv_min/max = 800`）。

**踩坑**：名字是运行期写进 scan response 的，写入下标必须从 `4` 开始（`9,0x09,'O','D',…`），
写成 `2` 会把 `OD` 覆盖掉，名字变成 `C7F60700`——所有按 `namePrefix:"OD"` 过滤的工具
（HA、网页、CLI）都会“找不到设备”，而设备其实一直在广播。

#### 14.8.2 设备地址：每台设备独立（原版逻辑）

```c

if (nvds_get(NVDS_TAG_BD_ADDRESS) 有效) 使用;
else { 随机生成随机静态地址 -> 存入 NVDS }

```

- **不要固定地址**：多台设备会撞名、无法区分；

- 设备名 = `OD` + 地址后 6 位（如 `ODC7F607`），地址不同则名字不同；

- 若 NVDS 被写坏，地址会重新生成、名字随之改变——这也是“设备名突然变了”的根因。
  所以**图片不再写 NVDS**：现在存到 14.3 的专用扇区（`0x452000`），两者互不影响。

#### 14.8.3 电压采样已移除（2026-12-11）
这块板的 ADC 电压读数一直不可靠（详见 §14.5 的实测与历史），用户要求直接去掉：

- `cal_page.c` 里的 ADC 采样、`cal_battery_mv()`、`cal_battery_poll()` 全部删除，
  `main()` 不再调用，`cal_page.h` 同步删掉声明；

- 日历页右栏去掉电压行，改成 4 段均分（见 §14.5 UI 说明 / `v17_no_vbat_ui`）；

- BLE MSD 的 10 位电量字段固定填 **0（未知）**，status bit0 也不再置位；
  手机 / HA 里的电量会显示 0，属预期。
如果以后要恢复，先把 `cal_vbat_probe_boot()` 那段按 §14.5 的实测标定重新接回去，
再在 `od_msd()` 里把 mv/10 写回 `battery_voltage_low`。

### 14.10 功耗：空闲深睡 + 广播自适应（2026-12-11 已实现并实测）

#### 查到的现状（改之前）

| 项 | 状态 | 说明 |
|---|---|---|
| CPU 时钟 | **32 MHz** | `SystemConfig()` 只调 `drv_pmu_xtal32m_startup()`，64M 的 `xtal32m_x2_startup` 是注释掉的 |
| DCDC | 已开 | `board_init()` → `drv_pmu_dcdc_enable(true)` |
| I-CACHE | **原来是关的** | 代码 XIP 跑在 SFlash 上，每条指令都去读 flash：慢且费电。SDK 只在 `CONFIG_XIP_FLASH_ALL` 时开，本工程预编译没带；已显式打开 |
| 主循环 | **纯空转，从不睡** | `main()` 从没调用过 `pm_power_manage()`，也没有 `WFI` |
| ADC 采样 | 已删 | 之前每 30 s 还给 GPADC 上电一次 |
| shell / UART | 未初始化 | 只有编译进来的 shell 代码，没有启动 |
| 唤醒次数 | 24 次/天 → **1~2 次** | 见 14.4 |

#### 现在的实现（`main.c` + `ble.c`）

1. **空闲进 retention sleep**：
   - 主循环末尾 `pm_power_manage()`；面板刷新中 / BLE 有待发数据 / 上电 30 s 内持
     `pm_sleep_prevent(PM_ID_USER0)`，其余时间放开 → 深睡到下一个中断；
   - 面板状态机靠轮询推进，刷新期间用 10 ms 的 `evt_timer` 周期节拍唤醒；
   - **关键坑**：BLE 协议栈在 `rom_lib` 里，用的是 ROM 版 `rom_pm_sleep_prevent/allow`
     （状态位在 `0x20013F28`），本工程链接的 SDK `pm.c` 是另一份实现、`pm_env` 不共享。
     所以主循环里直接读 ROM 那两个字（`ble_allows_sleep()`），BLE 一占用就只 WFI、绝不深睡；
   - 上电后 30 s 内不深睡（`AWAKE_AFTER_BOOT_MS`），方便 SWD 连接/刷机。

2. **广播间隔自适应**（`ble.c`）：断开（或开机）后先 **0.5 s** 快广播 **120 s**，
   之后降到 **5 s**；下次连接再断开重新给 120 s 快窗口。

#### 实测（SWD 读全局变量）

| 检查 | 结果 |
|---|---|
| I-CACHE | `0xE0042000`：`CONFIG=0`、`STATUS.CSTS=1` → 已启用 |
| 快广播窗口 | 上电 3 s 读 `fast_adv_until`：比 `awake_until` 晚 **117.5 s**（≈120 s，RC32K 有 ~2% 偏差） |
| 切慢广播 | 125 s 后：`fast_adv_until=0`、`od_adv_intv=0x1F40`（8000×0.625 ms = 5 s）、`od_adv_err=0` |
| 深睡 | 空闲时 `od_loops` **5 s 只涨 5 圈 = 1 次/秒**（改之前面板刷新期间约 100 次/秒，空转是几十万次/秒） |
| 时间基准 | 深睡期间 PMU 定时器照走（120 s 窗口准时到点），日历零点调度不受影响 |
| 面板 | 刷新照常完成（`written=8000`，状态回到 IDLE） |
| 刷机 | 深睡状态下 SWD 仍能 attach（多次首连成功） |

#### 还留着的（可选，收益小）

- `idle_spi_pins` 空闲时 FLOAT，可改下拉；pad12（原 ADC 脚）建议输入+下拉；

- TIM0（LED PWM）停输出后时钟没关；

- 32k RC 漂移 ≈ 每天 40 s（14.4.1），要准需切 32k 晶振或做 ppm 补偿。

#### 广播在 120 s 后“消失”的修复（2026-12-11 补）
现象：开机能搜到，过一会儿再也搜不到。原因有三层：

1. 切慢广播时 `ob_gap_adv_stop(0)` 之后**立刻** `ob_gap_adv_start()`：栈里 stop 是异步的，
   紧跟的 start 会失败/被忽略 → 广播就没了。现在 stop 后延迟 100 ms 再开；

2. 更根本的：固件**从来没处理 `OB_GAP_EVT_ADV_STATE_CHANGED`**，广播一旦被停
   （超时 / 意外停止 / 自己切间隔）就永远停着。现在只要收到“已停止”且没在连接状态，
   就安排 100 ms 后重开广播；

3. 兜底：如果非预期停止累计到 3 次（多半是深睡把射频事件弄丢），
   置 `od_sleep_block=1`，主循环**放弃深睡**，宁可费电也要保证能被搜到。
新增可读的诊断量（SWD）：

| 变量 | 含义 |
|---|---|
| `od_adv_running` | 栈当前是否在广播（1/0） |
| `od_adv_stops` | 非预期停止次数（自己切的间隔不算） |
| `od_adv_intv` | 当前广播间隔（0x320=0.5 s，0x1F40=5 s） |
| `od_adv_tries` / `od_adv_err` | 开广播的调用次数 / 最后一次错误码 |
| `od_sleep_block` | 1 = 已放弃深睡（广播反复被停） |
若刷完仍搜不到：读 `od_adv_running` / `od_adv_stops` / `od_sleep_block` 就能定位是
“没在广播”“一直被停”还是“根本没起来”。

#### 待验证

- **BLE 连接/传图**：本机没有 BLE 适配器，深睡下连接是否稳、上传是否断流要真机测；
  若出问题，先把 `main.c` 里的 `can_sleep` 置假（或把 `AWAKE_AFTER_BOOT_MS` 拉大）再排查。

### 14.9 版本基线

| 版本 | 位置 | 说明 |
|---|---|---|
| **V14** | `backup\variants\v14`（含 `src/`、`v14.patch`、README） | **稳定基线**：日历/图片/对时/电压/BLE 正常，上传不断连；断电不保留图片 |
| V15 | 进行中 | 后续所有改动记为 V15，基于 V14 |

**回退**：

```bat

D:\Seafile\OM6626B\flash_clock.cmd "D:\Seafile\OM6626B\backup\variants\v14"

```

### 14.11 电池电压 V20：重新实现、双通道交叉校验、已实测（2026-12-11）
§14.5 把读数修对过，§14.8.3 又因为"不可靠"整段删掉。这一版不是把旧代码贴回去，而是
独立成模块、加两个通道互证、并且**只上报落在合理窗口里的值**——窗外一律报"未知"，
不再编一个数字出来。

**新增/改动**

| 文件 | 改动 |
|---|---|
| `src/batt.c` / `batt.h` | 新增：采样、标定、双通道交叉校验、合理性判断、5 分钟节拍 + 连接补采 |
| `src/main.c` | `od_batt_probe()`（开机一次）、主循环 `od_batt_tick(now)` |
| `src/ble.c` | `od_msd()` 填 10 位电压（10 mV/LSB，status bit0 = bit8）；连接事件里 `od_batt_request()` |
| `src/protocol.c` | 新增厂商命令 `0x00A4`（读电压 + 原始码 + 校验信息） |
| `src/od_port.h` | 版本 0.1.15 → **0.1.17** |
| `tools/flash.py` | 修 `check_board()` 缺冒号的语法错误（239f6f4 改板型时漏的，导致 `--write/--verify/--check` 直接 SyntaxError） |

**采样链路**：pad12 → pinmux `INPUT_MODE` + pad `FLOAT` → 清 `DAIF.PD_CFG0` 的 bit5/bit21
（bit21 `CALI_EN_VBAT` 复位为 1，会把输入切到内部基准）→ `drv_adc_init()` 后**等稳 100 ms** →
丢前 4 次转换、取 8 次**中位数** → `mv = code * 3292 / 12632 * trim`。

**标定（2026-12-11 重新锚定）**：万用表 3.292 V 时该通道读到 code 12632 →

**1 码 = 0.2606 mV**，满量程 ≈17.1 V。§14.5 那次锚点（3.00 V ↔ 13224）偏低 15%：
按今天的数反推，当时同一个码值其实是 3.45 V。一个万用表读数就能造成这种偏差，
所以锚点连同日期写在 `batt.c` 头注释里，`BATT_TRIM_PM` 留作不改公式的快速修正。

**双通道**：每次采样读 GPIO12（`ADC_CH_GPIO12`，通道位 bit9）；**开机那一次**、以及之后每 8 次
再读一遍芯片内部 VBAT 通道（bit1），两路码值都留在 `od_batt_alt` / flags 里。
本板实测两路**码值完全相同**（12632 vs 12632、12648 vs 12648），Pin30 确实就是 VCC 节点。

**合理窗口**：code 6500–14000（≈1.69–3.65 V，按新标定）。窗外视为采错通道，报 0 = 未知；
GPIO12 无效而 VBAT 通道有效时自动改用后者（flags bit2）。

**节拍与功耗**：一次采样 ≈100 ms 等稳 + 12 次转换。**每 5 分钟一次**——按 60 s 算，一年要多耗
~60 mAh，对 CR2032（220 mAh）不能忽略。为了让"连上就能读到新值"，连接事件会把下一次采样
提前到 2 s 后（`od_batt_request()`），采样完成后 ADC 模拟块关掉（`ADC_CONTROL_DISABLE_CLOCK`）。

**三个读法**

| 途径 | 内容 |
|---|---|
| 广播 MSD（16 B） | 最后两字节：`battery_voltage_low` + `status`，单位 10 mV，status bit0 = bit8（3296 mV → 330） |
| 厂商命令 `0x00A4` | 回 `[00, A4, mv_lo, mv_hi, code_lo, code_hi, alt_lo, alt_hi, flags]`；flags：1 = GPIO12 有效，2 = VBAT 通道有效，4 = 用的是 VBAT，8 = 本次做了交叉校验，16 = 因刷屏推迟 |
| SWD | `od_batt_mv` / `od_batt_code` / `od_batt_alt` / `od_batt_flags` / `od_batt_count` |

**实测（V20，i2c0，172,408 B，已刷入本板）**

| 项目 | 结果 |
|---|---|
| 万用表 VCC | **3.292 V** |
| 固件读数（SWD / BLE 一致） | **3296 mV**（code 12648）→ 与表差 4 mV（0.12%） |
| 开机采样 | flags `0x0B`（两路都有效 + 已交叉校验） |
| 两路一致性 | 12632 = 12632、12648 = 12648（完全相同） |
| BLE 广播 MSD | 3300 mV（10 mV 量化） |
| 连接补采 | 连接后 `od_batt_count` 由 1 → 2，说明补采生效 |

**精度说明**：单点标定只能定"比例"，定不了"零点"。若以后在另一个电压点（比如电池放到 2.8 V）
再用万用表对一次，发现仍差固定偏移，就再加一个偏移项；目前 3.29 V 这一点差 4 mV。

**没动的**：日历页右栏的电压行仍是 §14.8.3 删掉的状态（本次只做"读得到、读得对"，
UI 要显示的话改 `cal_page.c` 一处即可）。

### 14.12 广播"只有开机时搜得到"——空中抓包定位与修复（2026-12-11）
用户反馈：开机那会儿能找到设备，过一会儿就再也搜不到。§14.10 改过一版（stop 后延 100 ms
再 start），但当时本机没有 BLE 适配器，只用 SWD 读了几个变量，**从没验过空中**。

**这次的方法**：用 `bleak` 直接抓广播包，看**相邻包的间隔**，而不是"扫到没扫到"。
Windows 的扫描占空比很低（0.5 s 广播，60 s 只收到 20–35 个包），所以"这一分钟没扫到"
完全可能是扫描端漏听——必须看间隔才能判断设备到底在不在发。

**测到的三件事**

| 状态 | 实测 |
|---|---|
| 开机快广播（0.5 s 间隔） | 60 s 收到 23–34 个包，正常 |
| 120 s 后切 5 s 间隔 | 每 **40.0 s** 才一个包（gaps 40.0 / 40.0 / 40.0），不是 5 s |
| 改成固定 0.5 s、不做任何 stop/start | 300 s 收到 **134–153 包**（中位间隔 1.5–2.0 s），长时间稳定 |
结论：**那次"快广播窗口到期 → 改间隔 → stop → 100 ms 后 start"把控制器搞成了
"栈里认为在广播、空中几乎不发"的静默状态**，而且不会自愈。

**顺带测出的两个坑（都很坑）**

1. 间隔值 `1000` 实测是 **0.625 s**（0.625 ms/单位，正常），但 `8000` 实测是 **40 s**
   （正好 8000 × 5 ms）——长间隔这条路上还有单位/上限问题。以后想用慢间隔，
   必须先用空中抓包确认真的生效，别信 API 返回值。

2. 栈**不是每次 start 都报 `STARTED` 事件**：实测 `adv_up` 常为 0，而空中一直在发包。
   所以不能把"没收到 STARTED"当成"没在广播"，否则会重复 start，正好又踩进上面的静默状态。

**修复（`ble.c`）**

- 广播间隔固定 `ADV_INTV = 800`（0.5 s），**删掉**"2 分钟快 / 之后 5 s 慢"的切换和整段
  stop/start 逻辑；

- `adv_params` 只在 start 之前赋值（栈持有该指针，广播中改属于未定义行为）；

- 只在确认"当前没在广播"时 start；

- 保留 60 s 兜底：60 s 没任何进展就再发一次 start（实测能把静默状态救回来；长期
  `od_adv_tries` 只有 1–2 次，不会形成重试风暴）。

**功耗取舍**：0.5 s 固定广播，每次事件约 2 ms 射频 + 唤醒 → 平均约 **20 µA**，
CR2032（220 mAh）仍是一年量级；比"搜不到"划算得多。真要慢间隔，
先把 §14.12 里的抓包方法用上再说。

**复测方法（以后改这块必做）**

```bash

# 数包并看间隔（本机 Intel 蓝牙即可）
python D:\Seafile\OM6626B\.work\scan_300.py

# 连上去读电压（顺便验证连接/断开后广播能恢复）
python D:\Seafile\OM6626B\.toolchain\ble_batt.py

```

`tools/flash.py` 的 `check_board()` 少冒号的语法错误也一并修了（`239f6f4` 改板型时漏的，
导致 `--write/--verify` 直接 SyntaxError）。
