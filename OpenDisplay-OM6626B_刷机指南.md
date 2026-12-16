# OpenDisplay-OM6626B 刷机指南（Windows 环境实测整理）

> 仓库：<https://github.com/thelok1s/OpenDisplay-OM6626B>
> 本地位置：`D:\Seafile\OM6626B\OpenDisplay-OM6626B`（main 分支，commit `71401d3` "Initial commit for 0.1.7v"，2026-12-03）
> 整理时间：2026-12-06

---

## 0. 先说三件最关键的事

1. **这个仓库没有发布任何 Release**（GitHub API 查到的 release 数为 0），README 里写的“从 Releases 下载固件”走不通。**本次已在本机把 `i2c0`/`i2c1` 两个变体编好并通过校验**（见 0.1 节）。
2. **刷机走 SWD（SWCLK/SWDIO + OpenOCD），不是 OM6626 的 UART ISP**。仓库通过一段下载到 SRAM 的小程序去写片内 SFlash，因此不能用昂瑞微的 OmBleIspStudio/BleIspTool 代替。
3. 仓库的脚本是 **POSIX 风格**（`listen.sh` 要 `sh`，`flash.py` 要 Unix 的 `fcntl`）。所以：

   - **构建**：**本次已在本机编好**（见下方 0.1）；要自己重建则 Linux/WSL 最省事（也可 Windows + Git Bash，见路线 C）；
   - **刷机**：可以完全在 Windows 原生做——本机已装 OpenOCD 0.12.0，配合本目录的 `flash_win.py` 即可，**不需要 usbipd 直通**。

### 0.1 固件已经编好了（2026-12-06 在本机完成）

两个变体都已用 **xPack GNU Arm Embedded GCC 12.3.1-1.2** + FreeInk SDK `8c6818d` 编译，并通过仓库自带的镜像校验（SP / 复位向量 / BIN-HEX 一致性 / 应用区范围）。

| 变体 | 镜像目录 | BIN 大小 | 占用扇区 | 适用范围 |
|---|---|---|---|---|
| **`i2c1`（推荐）** | `OpenDisplay-OM6626B\targets\om6626\build\i2c1` | **174,936 B** | 43 扇区（0x00404000–0x0042EFFF） | BLE + 显示 + RGB + **NFC** |
| `i2c0` | `OpenDisplay-OM6626B\targets\om6626\build\i2c0` | 171,544 B | 42 扇区（0x00404000–0x0042DFFF） | BLE + 显示 + RGB，SWD 独占 |

SHA-256：

```
i2c1  395d584247d61706f4add07e063bc73eb66de0bdfa4f07624e1b1e17a4106815  opendisplay-zkc21b-nae4.bin
i2c0  98935594688f3bc653c048d7d9bb1380f7156785f09c9d0557ed57498896d412  opendisplay-zkc21b-nae4.bin
```

> **flash 分区（2026-12-11 起）**：应用区 `0x404000..0x451FFF`（**312 KB**），
> 紧接着 `0x452000..0x454FFF`（12 KB）是**固件自己的图片存储区**（上传的照片存这里，
> 见 `targets/om6626/src/protocol.c` 的 `IMG_STORE_ADDR`）。
> `tools/ram-flash.c` 的 `END_SECTOR = 0x52000` 与 `tools/image_bundle.py` 的
> `WRITER_END = 0x00452000` 都停在应用区末端，所以刷机**不会碰到图片区**；
> boot + CPFT（`0x400000..0x404000`）由 `FIRST_SECTOR` 保护。
> `i2c1`（174,936 B）余量约 145 KB。固件空闲会进深睡，**上电后 30 s 内保持清醒**，刷机可以趁这段时间连。

重建方式（不依赖 make/sh，纯 Python 驱动）：

```powershell
cd D:\Seafile\OM6626B\.toolchain
python fetch_deps.py            # 需要时重新拉 SDK / uzlib / qrcode（会校验 SHA-256）
python build_win.py --i2c 1     # 或 --i2c 0
```

- 工具链在 **`D:\Tools\xpack-arm-none-eabi-gcc-12.3.1-1.2`**（1.4GB，特意放在 Seafile 同步目录之外，避免同步爆炸）；换位置时设环境变量 `ARM_GCC_TOOLCHAIN` 指向工具链根目录。
- 构建是**确定性**的：同样的源码两次编译出的 BIN 字节完全一致（已用上面的 SHA-256 复验）。
- `.toolchain\build_win.py` 复刻了 Makefile 的 58 个编译单元、324K linker script 派生、`ram-flash` 和 `SHA256SUMS` 生成。

**只想刷机的话，直接跳到第 5.3 节。**

---

## 1. 这固件是给什么板子的

| 项目 | 内容 |
|---|---|
| 目标板 | **ZKONG ZKC21B-NAE4**（PCB 丝印 `ZK_EL_OM26V/26SM/26SF_V1.3`） |
| 主控 | OnMicro **OM6626B**，QFN32，1MB SFlash |
| 屏幕 | 152×296 四色（黑/白/黄/红）**JD79661**，SPI1，8MHz |
| 其他 | RGB 灯（Timer PWM）、NT3H1201 NFC（仅 `I2C=1` 变体） |
| BLE | 设备名 **`OD-ZKC21B`**，服务/特征 UUID `0x2446`，广播含 MSD `0x2446` |
| 出厂固件 | OMBLE2 2.4.7607（被本固件替换的是**应用区**，出厂 boot/校准区保留） |

引脚（板级，来自 `targets/om6626/README.md`）：

| 信号 | GPIO | 备注 |
|---|---|---|
| EPD CS / SCLK / MOSI | 22 / 15 / 21 | SPI1 mode0，CS 低有效 |
| EPD DC / RESET / BUSY / EN | 20 / 16 / 3 / 7 | BUSY 低=忙 |
| RGB R/G/B | 4 / 18 / 17 | PWM，低有效 |
| **SWCLK / SWDIO** | **0 / 1** | 刷机、调试；`I2C=1` 时 NFC 会短暂借用 |
| BOOT / UART TX,RX / MCU RESET | 4 / 5,6 / 13 | ROM ISP 保留（本固件刷机不用它） |

---

## 2. 刷机原理（理解这一点能避开 90% 的坑）

- 片内 1MB Flash 布局：`0x00400000` 起是 **boot + 校准区（前 16KB，含 CPFT 出厂校准）**，**应用区从 `0x00404000` 开始**，本固件链接长度上限 **312KB**（`verify_image.py`：`FLASH_END=0x452000`），其后 `0x452000..0x454FFF` 是固件的图片存储区。
- SRAM 写入器现在的范围是 **`0x00404000`–`0x00451FFF`（312KB 应用区）**，
  `image_bundle.py` 的 `WRITER_END` 与 `tools/ram-flash.c` 的 `END_SECTOR` 必须保持一致；
  boot + CPFT（`0x400000–0x404000`）由 `FIRST_SECTOR` 挡住。
- 流程：`flash.py` 先把 `ram-flash.bin` 载入 SRAM `0x2000F000` 运行 → 通过邮箱（`0x2000F800`）下发命令 → 由它擦/写/校验 4KB 扇区。
- **写入顺序**：先写数据扇区，**最后才写含中断向量表的 0 号扇区**，所以中途掉电通常还能救。
- **刷写前自动整片备份 1MB** 到 `.work/swd-*/before-flash.bin`，并逐扇区校验、写后整体回读比对，同时确认 boot/CPFT 区未被改动。
- **板级校验**：会读 `0x004A7000` 的板型/屏幕描述，必须匹配 `ZKC21B-NAE4`（字串 `ZKC21B-NAE4`），否则拒绝刷写。所以刷错板子不会变砖，但也不会成功。
- **看门狗**：板子上电后会启动 WDT，会强行断开 SWD。所以必须先用 OpenOCD 的调试 profile **暂停 WDT 并 halt CPU**（脚本打印 `OM26_READY`），再刷。

---

## 3. 硬件准备与接线

| ST-Link v2 | 板子 |
|---|---|
| SWCLK | **GPIO0**（QFN32 的 Pin16） |
| SWDIO | **GPIO1**（Pin15） |
| GND | GND / EPAD |
| 3.3V（可选） | VCC（Pin24），也可用 CR 电池供电 |
| VTref（探测头需要时） | 接板子电源 |

要点：
- 用 **3.3V 电平**探头；不要给 5V。
- **不需要接 BOOT，也不需要接硬件复位**（实测的 ST-Link 连接路径两者都不用）。
- 板子如果已经被原厂固件把 GPIO0/1 复用走，**先断电 30 秒冷启动**再连。
- 已验证组合：**ST-Link v2 + OpenOCD 0.12.0**；CMSIS-DAP（含 Blue Pill 的 dap42）也可，换 `cmsisdap.cfg`。
- 刷 `I2C=1` 固件时，**调试器接着会导致 NFC 读写失败**——测 NFC 要拔掉 SWD 线并重新上电。

### 3.1 用 ST-Link 还是 J-Link？

**用 ST-Link（或 CMSIS-DAP），不要用 J-Link。**

| 探头 | 仓库支持 | 本机情况 | 结论 |
|---|---|---|---|
| **ST-Link v2** | 有 `stlink.cfg`（HLA）；本机另配了 `om26-stlink-swd.cfg` | OpenOCD 0.12.0 已装，**首选** | ✅ 作者台架实测组合，走全套脚本 |
| CMSIS-DAP | 有 `cmsisdap.cfg`，用的是标准 `swd` transport | 需自备探头（dap42 / debugprobe 等） | ✅ 开箱可用 |
| **J-Link** | 仓库**没有**配置，需自建 | OpenOCD 已编译 jlink 驱动，配置解析已通过；但见下 | ⚠️ 仅在只有 J-Link 时用 |

为什么 J-Link 不推荐（都是可验证的硬限制，不是口味问题）：

1. **Windows 驱动冲突**：OpenOCD 的 jlink 驱动走 libusb，需要先用 **Zadig 把 J-Link 的 USB 接口换成 WinUSB**；换完之后本机装的 **SEGGER J-Link V9.94（`D:\tools\SEGGER\JLink\JLink_V994`）就认不到探头了**，要用 JLink.exe/J-Flash 得再把驱动换回去。一来一回很折腾。
2. **J-Flash 本身烧不了这颗芯片**：SEGGER 的器件库里没有 OnMicro/OM6626 条目，而 OM6626B 是片内 SFlash（经芯片自己的 SPI 控制器访问），没有现成 flash 算法。所以"J-Link 直刷"这条路走不通。
3. **就算用 OpenOCD 驱动它，J-Link 也只是当 SWD 探针**：真正写 Flash 的仍然是仓库的 RAM loader（`ram-flash.bin`），跟 ST-Link 没有任何区别，拿不到任何好处。
4. 另外便宜的 J-Link OB / 克隆版常被 OpenOCD 拒绝（固件校验），而 ST-Link v2 十几块钱就能买到。

如果手上**只有 J-Link**，用这个（配置已生成并验证解析通过 `JLINK_CFG_OK`）：

```powershell
cd D:\Seafile\OM6626B\OpenDisplay-OM6626B
openocd -f "D:\Seafile\OM6626B\om26-jlink-swd.cfg" -f tools/openocd/hold.tcl -f tools/openocd/om26-debug-profile.tcl `
  -c "bindto 127.0.0.1" -c "tcl_port 6666" -c "telnet_port disabled" -c "gdb_port disabled" `
  -c "set om26_uart keep" -c "adapter speed 1000" -c init -f tools/openocd/apply-profile.tcl
```

（前提：先用 Zadig 把 J-Link 换成 WinUSB；接线与 ST-Link 完全相同。后续 `flash_win.py` 命令不变。）

---

## 4. 选择路线

| 路线 | 构建 | 刷机 | 适合 |
|---|---|---|---|
| **A（推荐）** | 已编好（见 0.1）；重建用 WSL2/Linux | **Windows 原生** OpenOCD + `flash_win.py` | 本机现状最省事；不用折腾 USB 直通 |
| B | WSL2 / Linux | WSL2 内 OpenOCD（usbipd 直通 ST-Link） | 想一条命令全在 Linux 里 |
| C | Windows + Git Bash + xpack GCC | Windows 原生 | 不想装 WSL；本次实际用 Python 驱动完成（见第 7 节） |

---

## 5. 路线 A：Windows 直接刷机（固件已编好；附 WSL 重建方法）

### 5.1 装 WSL 与构建环境（只需一次）

管理员 PowerShell：

```powershell
wsl --install -d Ubuntu-24.04
# 装完按提示设置 Linux 用户名/密码；若提示需要重启，重启后会自动进入 Ubuntu
```

进入 Ubuntu 后（以下都在 WSL 里执行）：

```bash
sudo apt update && sudo apt install -y build-essential python3 curl git unzip

# xPack ARM GCC 12.3.1-1.2（README 指定版本）
curl -L -o /tmp/gcc.tar.gz \
  https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/download/v12.3.1-1.2/xpack-arm-none-eabi-gcc-12.3.1-1.2-linux-x64.tar.gz
tar -xzf /tmp/gcc.tar.gz -C "$HOME"
export PATH="$HOME/xpack-arm-none-eabi-gcc-12.3.1-1.2/bin:$PATH"
arm-none-eabi-gcc --version     # 应显示 12.3.1 2023...
```

> 建议把 `export PATH=...` 写进 `~/.bashrc`，否则每开一个终端都要重设。

### 5.2 编译固件

> **本机已经编好了（见 0.5 节），这一节只在你想自己重建时用。**

```bash
# 直接在 /mnt/d 下编译会很慢，先拷到 WSL 家目录
cp -r /mnt/d/Seafile/OM6626B/OpenDisplay-OM6626B ~/od
cd ~/od

make deps          # 拉 freeink SDK (8c6818d) / uzlib / qrcode，并校验 SHA-256
make build I2C=1   # I2C=1 = BLE+显示+RGB+NFC；I2C=0 = 不要 NFC，SWD 独占
```

- 依赖是**联网从 GitHub 拉取**的（`codeload.github.com`、`raw.githubusercontent.com`），WSL 里要能访问。
- 产物在 `targets/om6626/build/i2c1/`：
  - `opendisplay-zkc21b-nae4.bin` / `.hex` / `.elf` / `.map`
  - `ram-flash.bin`（SRAM 写入器）
  - `SHA256SUMS`（三个文件的校验清单，刷机脚本会核对）
- 校验镜像（可选，`make build` 内部已做一次）：

```bash
make verify IMAGE_DIR=targets/om6626/build/i2c1
# 输出：Verified SHA-256 and application range 0x00404000–0x004XXXXX
```

本机直接在 Windows 上编译，产物已经在 `D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\i2c1`，**不需要再拷贝**。如果你是在 WSL 里重建，把整个 `build/i2c1` 目录（含 `SHA256SUMS`）拷回 Windows 任意位置，后面命令里的 `--image-dir` 换成那个路径即可。

### 5.3 在 Windows 刷机

本机已装 `openocd`（xpack 0.12.0，`openocd.exe` 在 PATH 里）、`python` 3.13。两个终端配合：

**终端 1：启动监听（保持不关）**

```powershell
cd D:\Seafile\OM6626B\OpenDisplay-OM6626B
openocd -f "D:\Seafile\OM6626B\om26-stlink-swd.cfg" -f tools/openocd/hold.tcl -f tools/openocd/om26-debug-profile.tcl `
  -c "bindto 127.0.0.1" -c "tcl_port 6666" -c "telnet_port disabled" -c "gdb_port disabled" `
  -c "set om26_uart keep" -c "adapter speed 1000" -c init -f tools/openocd/apply-profile.tcl
```

> ⚠️ **本机 OpenOCD 的坑（已实测）**：这台机器装的是 xPack OpenOCD 0.12.0，**编译时不带 HLA**，直接用仓库的 `tools/openocd/stlink.cfg` 会报
> `Debug adapter doesn't support 'hla_swd' transport`。所以我加了一份等价的 `om26-stlink-swd.cfg`（只把 `hla_swd` 换成 `swd`，其余 dap/target 定义完全相同），已确认能正常解析并进入 `adapter speed` 阶段（没有接 ST-Link 时才停在 `Error: open failed`）。
> 如果你的 OpenOCD 是 Ubuntu/Debian 自带（带 HLA），也可以改用仓库原版 `-f tools/openocd/stlink.cfg`。

- 直到出现 `OM26_READY ...` 才算就绪（脚本会在 17 秒内反复确认看门狗已暂停）。
- 若报错/连不上，把 `adapter speed 1000` 改成 **`100`** 再试。
- 想用 CMSIS-DAP：把 `stlink.cfg` 换成 `cmsisdap.cfg`。
- 想看 UART 日志：把 `set om26_uart keep` 改成 `uart1`（路由到 GPIO5/6）。

**终端 2：检查 → 写入 → 校验**

```powershell
cd D:\Seafile\OM6626B

# 1) 只读体检：CPU ID、板型、屏幕 profile、出厂校准 CRC、只读 ROM 签名、镜像是否放得下
python flash_win.py --image-dir "D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\i2c1" --check

# 2) 备份 + 写入 + 逐扇区校验（会自动先备份 1MB）
python flash_win.py --image-dir "D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\i2c1" --write --reset

# 3) 回读比对（可随时再跑）
python flash_win.py --image-dir "D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\i2c1" --verify
```

- 只备份不写：`python flash_win.py --backup`（`--backup` 不需要 `--image-dir`）。
- 备份/过程文件在 **`OpenDisplay-OM6626B\.work\swd-*\`**：
  `before-flash.bin`（整片 1MB 原始镜像）、`before-boot.bin`、`before-app.bin`、`sector-progress.txt`。
  **刷机前把 `before-flash.bin` 另存一份**，这是唯一的后悔药。
- `--write` 输出里每一步都会打印 `Programming 0x0040XXXX` / `Verified 0x0040XXXX`，最后是 `Full application verification passed`。
- `--reset` 后如果 ST-Link HLA 打印 `Error setting register pc`，**这是已知误报**，只要 OpenOCD 报告 `running` 就行，用 BLE 确认固件版本。

---

### 5.4 只做备份（不刷机，推荐第一次先跑这个）

**一键方式**：双击 [备份固件.cmd](备份固件.cmd)。它内部调用 `.toolchain\backup_once.ps1`，流程是「启动 OpenOCD → 等 `OM26_READY` → 只读 1 MB → 关掉 OpenOCD → 打印备份路径与 SHA-256」，不需要开两个终端。

**手动方式**（效果相同）：

```powershell
# 终端 1：挂住内核并暂停看门狗，出现 OM26_READY 才算就绪
cd D:\Seafile\OM6626B\OpenDisplay-OM6626B
openocd -f "D:\Seafile\OM6626B\om26-stlink-swd.cfg" -f tools/openocd/hold.tcl -f tools/openocd/om26-debug-profile.tcl `
  -c "bindto 127.0.0.1" -c "tcl port 6666" -c "telnet port disabled" -c "gdb port disabled" `
  -c "set om26_uart keep" -c "adapter speed 100" -c init -f tools/openocd/apply-profile.tcl

# 终端 2：只读备份（不需要 --image-dir）
cd D:\Seafile\OM6626B
python flash_win.py --backup
```

产物在 `OpenDisplay-OM6626B\.work\swd-*\`：

| 文件 | 内容 |
|---|---|
| `before-flash.bin` | **整片 1 MiB**，`0x00400000` 起，唯一的后悔药 |
| `before-boot.bin` | 前 16 KB（boot + CPFT 出厂校准） |
| `before-app.bin` | 应用区 |
| `before-*-repeat.bin` | 重复读取的比对副本 |

备份脚本内部已经做了：两次读取逐字节比对、CPFT 校准区 CRC 校验、整片与分段一致性校验。成功时会打印 `Full backup SHA256 ...`。

**如果连不上**（`OM26_READY` 不出现）：

1. **BOOT 焊盘先接 GND，再给板子上电**，并保持低电平——这一步让原厂固件不运行，GPIO0/1 才回到 SWD；
2. 拔插 ST-Link USB 重新上电，再跑脚本；
3. 仍然失败且日志是 `unknown/unexpected STLINK status code 0x5` → SWD 没应答（调试口被固件锁 / 芯片睡眠 / 焊盘没连通），改走 UART ISP。

---

## 6. 路线 B：全部在 WSL/Linux 里刷

如果不想用 `flash_win.py`，就走作者原始路径。需要把 ST-Link 直通给 WSL：

```powershell
# Windows（管理员）
winget install --exact usbipd
usbipd list                     # 找到 ST-Link 的 BUSID，例如 2-3
usbipd bind --busid 2-3         # 首次需要，管理员
usbipd attach --wsl --busid 2-3 # 每次插拔后重做
```

WSL 里：

```bash
sudo apt install -y openocd python3
lsusb                            # 应能看到 STMicroelectronics ST-LINK
cd ~/od

# 终端 1
tools/listen.sh stlink

# 终端 2
python3 tools/flash.py --image-dir targets/om6626/build/i2c1 --check
python3 tools/flash.py --image-dir targets/om6626/build/i2c1 --write --reset
python3 tools/flash.py --image-dir targets/om6626/build/i2c1 --verify
```

常见坑：`LIBUSB_ERROR_ACCESS` → 加 udev 规则或 `sudo`；`usbipd attach` 后 ST-Link 在 Windows 侧消失属正常；ST-Link 有时需要先用 Zadig 换成 WinUSB 驱动。

若 Ubuntu 的 OpenOCD 也报 `Debug adapter doesn't support 'hla_swd' transport`，把 `tools/listen.sh` 里的 `-f "$cfg/stlink.cfg"` 换成 `-f /mnt/d/Seafile/OM6626B/om26-stlink-swd.cfg`（或直接用 CMSIS-DAP 走 `cmsisdap`）。

---

## 7. 路线 C：纯 Windows 构建（不装 WSL）

> 本次编译实际走的就是这条路的等价实现：`.toolchain\build_win.py` 用 Python 复刻了 Makefile 的编译/链接规则（58 个目标文件、324K linker script、ram-flash、SHA256SUMS），只依赖 xPack GCC + Python，不需要 make/sh/sed/shasum。**已成功产出 i2c0/i2c1 两个变体。** 下面的 winget 方案是给想保留 `make` 流程的人准备的。

需要凑齐：`sh / sed / grep / curl / tar / make / shasum / arm-none-eabi-gcc 12.3.1`。

```powershell
winget install --exact Git.Git          # 提供 sh、sed、grep、curl、tar、shasum(Perl)
winget install --exact ezwinports.make  # 或 GnuWin32.Make
# ARM GCC：下载 xpack 12.3.1-1.2 的 win32-x64 zip，解压后把 bin 加进 PATH
```

然后在 **Git Bash** 里：

```bash
cd /d/Seafile/OM6626B/OpenDisplay-OM6626B
make deps && make build I2C=1
```

注意：
- 该 Makefile 用了 `sh -c` 片段、`sed`、`shasum`、`/` 路径，MSYS 下通常能过，但**不是作者验证过的组合**；
- `shasum` 缺失时报 `shasum: command not found`，用 Git Bash 自带 Perl 版即可；
- 编译产物路径仍是 Windows 路径，刷机不受影响。

---

## 8. 刷完怎么验证

BLE 侧（需要 `uv`：`pip install uv`）：

```powershell
cd D:\Seafile\OM6626B\OpenDisplay-OM6626B
uv run --no-project --with "py-opendisplay[cli]==8.3.1" --python 3.13 opendisplay scan
uv run --no-project --with "py-opendisplay[cli]==8.3.1" --python 3.13 opendisplay info --device OD-ZKC21B --json
uv run --no-project --with "py-opendisplay[cli]==8.3.1" --python 3.13 opendisplay upload --device OD-ZKC21B --dither-mode none examples/four-colors.png
```

- 多个标签同名时用 `--device <ID>` 指定（Linux 下是 `OD_DEVICE=...`）。
- 设备名 `OD-ZKC21B` 出现、`info` 能读出型号/版本、上传 `examples/four-colors.png` 后屏幕刷新，即刷机成功。
- 屏幕应显示开机二维码/Logo（`src/boot.c`），随后可被 OpenDisplay App/Toolbox 连接。
- `I2C=1` 想测 NFC，先**拔掉 SWD 线并重新上电**。

---

## 9. 失败与回滚

| 情况 | 处理 |
|---|---|
| 刷到一半断电/断线 | 先跑 `--check`；`sector-progress.txt` 记录了烧到哪；0 号扇区最后写，一般仍可重刷 |
| 想恢复出厂固件 | 用 `.work/swd-*/before-flash.bin` 整片回写（1MB，`0x00400000` 起）。仓库没有一键还原命令，可用 OpenOCD 手工 `load_image`，或用原厂 ISP 工具写回应用区 |
| 板子完全无响应 | 断电 30 秒冷启动，重插 SWD，再等 `OM26_READY` |
| 看门狗把 SWD 踢掉 | 就是必须用 `om26-debug-profile.tcl` 的原因；确认 `OM26_READY` 里 `wdt_key=0x06666`、`gpio0=0 gpio1=0` |
| 改了寄存器想还原 | 在同一个 OpenOCD 会话里 `python tools/debug.py rollback`（PowerShell 下用 `python flash_win.py` 做不到，需 Linux；或 GDB `monitor om26_profile_rollback`） |
| 板型不符 | `check_board` 会直接报 `Board model or display profile mismatch`，不会写 Flash |

---

## 10. 常见问题速查

| 现象 | 原因/解法 |
|---|---|
| `SWD error: [Errno 10061]` / 连不上 6666 | 终端 1 的 OpenOCD 没起来或没到 `OM26_READY`；端口被占用 |
| `Another SWD operation is using port 6666` | 已有 `flash.py`/调试会话占用；关掉或换 `--port` |
| `Expected OM6626B Cortex-M4` | SWD 没连上/芯片没供电/线序反 |
| `Debug adapter doesn't support 'hla_swd' transport` | 本机 xPack OpenOCD 不带 HLA → 用 `om26-stlink-swd.cfg`（见 5.3），或换 CMSIS-DAP |
| `Error: open failed`（无 ST-Link 时报） | 没插探头/驱动没装，属正常提示 |
| `Run the SWD listener and wait for OM26_READY` | profile 没应用成功，重开终端 1；先把速率降到 100 |
| `Image exceeds the sector range supported by the OpenOCD writer` | 固件超过写入器范围（现为应用区 312 KB，见 §2） |
| `Live flash differs from the packaged release` | 板子里不是这份镜像（版本不符），先 `--write` |
| `Board model or display profile mismatch` | 硬件不是 ZKC21B-NAE4 |
| ST-Link HLA `Error setting register pc` | 已知误报，用 BLE 验证 |
| 编译时 `shasum: command not found` | Windows 下缺 shasum，见路线 C |
| `OnMicro SDK missing` | 没跑 `make deps`，或 `SDK_ROOT` 指错 |

---

## 11. 风险提示（务必看）

- 这是**非官方移植**，作者明确说不建议用于量产、保修自负。
- **第一次写入前一定保留 `before-flash.bin`**（1MB 整片），这是唯一能回到出厂状态的凭据。
- 不要试图改 `0x00400000–0x00404000` 这 16KB（boot + CPFT 出厂校准），刷机脚本本身也会校验这部分没被改动。
- 刷写过程中不要拔线、不要断电；中断后先 `--check` 再决定是否重刷。
- 屏幕/引脚是按 ZKC21B-NAE4 写死的，换板子（哪怕是同为 OM6626B 的其他 ESL）需要改 `board.c`/`panel.c` 并重建 profile。

---

## 12. 仓库小问题（不影响刷机）

- README 链接的 `docs/firmware-unified.md` 在仓库里**不存在**（只有 `config.md` 和 `openocd.md`）。
- README 说“从 Releases 下载”，但仓库**没有任何 Release 标签**，只能自建。
- 代码里定义的是 `CONFIG_OM6626A=1`（SDK 侧配置名），实际板子是 OM6626B —— 两者寄存器基本兼容，属于沿用 SDK 的命名，不必改。






