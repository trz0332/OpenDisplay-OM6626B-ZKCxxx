# V18 — 上传的照片存进 flash（2026-12-11）

## 结果

- 上传的图片（7625 B，2bpp）现在**掉电不丢**：传完立即写 flash，开机自动显示上次那张。
- 不再写 NVDS —— 之前把 7625 字节塞进 NVDS 会把 BLE 地址记录挤掉（设备名每次重启都变），
  这也是那段持久化被停用的原因。

## flash 布局

| 区域 | 地址 | 说明 |
|---|---|---|
| boot + CPFT | `0x400000..0x403FFF` | 出厂区，不动 |
| 应用区 | `0x404000..0x451FFF` | **312 KB**（原 324 KB，末尾 12 KB 让出来） |
| **图片存储** | `0x452000..0x454FFF` | 12 KB，实际用前 2 个扇区 |
| 板型描述 | `0x4A7000` | `ZKC21B-NAE4` + 屏幕参数 |
| NVDS | `0x4F0000` | BLE 地址，图片不再碰它 |

图片区格式：`u32 magic('ODIM') | u32 length(7625) | u32 crc32 | u32 0` + 7625 字节图像。

## 实现（`protocol.c`）

```c
#define IMG_STORE_ADDR 0x00452000u       /* 应用区后面预留的 3 个扇区 */
uint32_t crc = crc32(image, sizeof(image));
__disable_irq();
for (s = 0; s < IMG_STORE_SECTORS; i++)  drv_sf_erase_sector(OM_SF, DRV_SFS_IFLASH, off + s*4096);
drv_sf_write(OM_SF, DRV_SFS_IFLASH, off, record, sizeof(record));          /* 16 B 头 */
drv_sf_write(OM_SF, DRV_SFS_IFLASH, off + 16, image, sizeof(image));
__enable_irq();
```

- 写之前先算 CRC，**同一张图重复上传不重复擦写**（用 RAM 里的 CRC 缓存判断；
  刚写完立刻 XIP 回读可能读到 flash 读缓冲里的旧数据，不能靠读 flash 比较）。
- `main.c` 开机 `if (od_image_load()) od_show_saved_image(...); else od_show_boot_banner(...);`
  —— **原来这个调用丢了**，所以以前“存了也不显示”。

## 配套改动（链接/刷机工具，保持数据区不被擦）

- `targets/om6626/Makefile`、`.toolchain/build_win.py`：链接脚本应用区 `324K → 312K`
- `tools/verify_image.py`：`FLASH_END = 0x452000`
- `tools/image_bundle.py`：`WRITER_END = 0x00452000`
- `tools/ram-flash.c`：`END_SECTOR = 0x52000`
  → 刷机范围停在图片区之前，刷固件不会擦掉照片；boot/CPFT 仍由 `FIRST_SECTOR` 保护。

## 实测（SWD 读回）

1. 写入后直接 dump 图片区：`4d49444f 00001dc9 7306eed2 00000000` + `0x55…`（magic/length/crc 对）；
2. 复位重启后：`img_saved_crc = 0x7306eed2`、`image[] = 0x55…` → `od_image_load()` 命中；
3. `flash_win.py --write` 后又 `--verify`：app 174,424 B 完全匹配，图片区未被改动。

## 产物

| 变体 | 大小 |
|---|---|
| `i2c0` | 171,032 B |
| `i2c1`（带 NFC） | 174,424 B |

## 注意

- 设备里仍留着验证写入的空白页（0x55）。固件把**整页 0x55 当作“没存过”**，
  所以现在开机会正常显示二维码启动页；上传照片后开机会显示那张照片。
- 屏幕只在传图完成 / 切页 / 零点重绘时刷新。

