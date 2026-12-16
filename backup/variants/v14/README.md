# V14 基线（2026-12-10）

移植固件（OpenDisplay · OM6626B）的稳定基线，**后续改动一律记为 V15**。
需要回退时，刷本目录的 `opendisplay-zkc26b-nae4.bin` 即可。

## 刷机

```bat
D:\Seafile\OM6626B\flash_clock.cmd "D:\Seafile\OM6626B\backup\variants\v14"
```

连不上时：BOOT 接 GND → 拔插 USB → 再执行上面的命令 → 断开 BOOT → 再拔插。

## 本版包含

| 功能 | 状态 |
|---|---|
| 开机版本号 | `FW: 0.1.14` |
| 日历页（7×6 月历 + 右栏年月日/农历/周数/电压） | ✅ |
| 图片上传（`0x0070/71/72`，DIRECT_WRITE） | ✅ |
| 页面切换 `0x00A2`（0 图片 / 1 日历 / 2 校准尺） | ✅ |
| 对时 `0x00A0`（10 字节） | ✅ |
| 电池电压 3.27 V（内部 VBAT + MSD 上报，锂锰纽扣曲线） | ✅ |
| BLE 名 `ODC7F607`（OD+MAC），0.5 s 广播，MSD 在主广播包 | ✅ |
| 睡眠 | 关闭（保证随时可连，电流较大） |
| 断电保留图片 | ❌ 不保留（读回逻辑已移除，避免崩溃） |
| NVDS 存图 + 地址恢复 | ✅ 写入（但开机不读回） |

## 文件

| 文件 | 说明 |
|---|---|
| `opendisplay-zkc26b-nae4.bin` | 固件镜像（SHA-256 `98ff9f59…`） |
| `.hex` / `.elf` / `.map` | 同一次构建的产物 |
| `ram-flash.bin` | SWD 写入器 |
| `src/` | 当时的全部应用源码（`targets/om6626/src`） |
| `v14.patch` | 相对上游仓库的完整 diff（含 SDK 外的脚本改动需另行备份） |

## 已知取舍

- 上传完成后图片只在内存，**切日历再切回图片**能显示，**断电后回开机画面**；
- 为保证 HA/网页随时可连，未启用睡眠；要做省电需另加"广播窗口"。

## 还原步骤

1. 用上面的刷机命令刷 `v14`；
2. 需要源码时，用 `v14.patch` 反向应用到上游仓库：
   ```bat
   cd D:\Seafile\OM6626B\OpenDisplay-OM6626B
   git checkout -- targets/om6626/src
   git apply "D:\Seafile\OM6626B\backup\variants\v14\v14.patch"
   ```
