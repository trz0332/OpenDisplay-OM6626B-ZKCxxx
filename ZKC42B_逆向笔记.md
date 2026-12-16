# ZKC42B-NE4 逆向笔记（2026-12-11）

## 硬件/镜像

| 项 | 值 |
|---|---|
| 板型串（`0x4A7000`） | `ZKC42B-NE4`（profile words: `0x6b3 0 0x0f10ff16 0x07031415 0x0a`） |
| MCU | OM6626 / Cortex-M4（DPIDR `0x2ba01477`） |
| 应用入口 | `0x404000`：SP=`0x2000b7b0`，reset=`0x004040e1` |
| 备份 | `backup/zk42/factory-1MiB.bin`，**只拿到 716,800 B（`0x400000–0x4AEFFF`）** |

备份不完整：探针在 dump 过程中反复从 USB 掉线（`unable to find a matching CMSIS-DAP device`），
另外目标看门狗会在 halt 后复位（`target was in unknown state when halt was requested`），
必须走“先 `om26_profile_apply` 暂停看门狗再 dump”的流程。

## 关键字符串（应用区）

- `EINK_wait_busy` @ `0x409c94`（由 `0x409c4e` 的 `adr r1, pc+68` 引用 → 该处是面板等待函数）
- `Ginit eink start` @ `0x4299ab`
- `panel reset check failed` @ `0x40ed9c`
- `version: %u.%u.%u` @ `0x43d188`
- `manufacturer:%x, product_type:%x, batch_num:%x, waveform_ver:%x`
- `ZKongt_LCP_SN`、`ZKC13F-NSE4`（另一型号串）

## 面板指令族：UC8159 / JD79661 一类

从 `0x40513c`（128×250 配置）反出的命令流形态：

```
reset; delay; 0x4D 0x78; 0x00 0x27 0x29; 0x03 0x10 0x54 0x44;
0x06 07 09 22 1F 16 2E 2A; 0x30 08; 0x50 0x37;
0x61 00 80 00 FA      <-- 分辨率 0x0080=128, 0x00FA=250
0xB4 0xD0; 0xB6 0x0F; 0xE3 0x22; 0xE9 01 10
```

`0x61` = 分辨率（2 字节 HRES + 2 字节 VRES）、`0x50` = VCOM、`0x30` = PLL、
`0xE3/0xE9` = 电源/省电、`0x4D` = PLL/时钟。这套不是 SSD1680/JD79668 的指令集。

## 400×300 配置的位置（`0x61` 后跟 `0x01 0x90 0x01 0x2C`）

| 地址 | 备注 |
|---|---|
| `0x405612` | 400×300 变体 A |
| `0x408086` | 400×300 变体 B |
| `0x409610` | 400×300 变体 C |
| `0x40bc1e` | 400×300 变体 D |
| `0x40c55e` / `0x40dd7e` / `0x410a64` 等 | 其它分辨率/变体 |

固件里带多套面板配置（128×250、296×152、400×300 等），由板型字串里的 `0x0a`
（2.13" 那块是 `0x0b`）选择。**尚未确定 ZKC42B-NE4 实际走哪个变体**，需要：
1. 跟踪 `0x4A7000` 那个字段的分发点（谁读了它、用它选面板表）；
2. 或直接看面板 FPC 丝印的控制器型号，比配置更可靠。

## 反汇编产物

`OpenDisplay-OM6626B/.work/zk42.dis`（整段 716 KB 的 Thumb 反汇编，26 万行）。

## 下一步

1. 用稳定探针补完 1 MiB 备份（`0x4AF000–0x4FFFFF`，含 NVDS / 出厂区）；
2. 定位板型字段 → 面板配置表的分发逻辑，确认 4.2" 走哪套初始化；
3. 新建 4.2" 工程：400×300、2bpp BWRY 帧（`400*300/4 = 30000` B），
   面板驱动按上面确认的序列实现，点亮后再调波形/方向/边界。
