# Windows 一键脚本（备份用）

这些是开发机上实际在用的脚本，**路径按 `D:\Seafile\OM6626B` 写死**，换机器要改 `$base` / `BASE`。

| 文件 | 作用 |
|---|---|
| `flash_21.cmd` | 双击刷 2.13"（默认 `targets/om6626/build/board21/i2c1`） |
| `flash_42.cmd` | 双击刷 4.2"（默认 `targets/om6626/build/board42/i2c0`） |
| `flash_21.ps1` | 2.13" 实际逻辑：抢 SWD 窗口 → 写入 → 复位，失败重试 |
| `flash_42.ps1` | 4.2" 同上 |

要点：

- 目标休眠后 SWD 关闭，脚本循环「起 OpenOCD → 等 `OM26_READY` → 写」，运行时给板子断电重上电；
- 写入前会校验板型（`ZKC21B-NAE4` / `ZKC42B-NE4`）并暂停看门狗，逐扇区回读校验；
- 目标板接线：`GP2→SWC`、`GP3→SWD`、`GND→GND`（Pico debugprobe / CMSIS-DAP）。

构建用仓库里的 `.toolchain/build_win.py`（不在此目录）：

```bat
python .toolchain\build_win.py --board 21 --i2c 1
python .toolchain\build_win.py --board 42 --i2c 0
```
