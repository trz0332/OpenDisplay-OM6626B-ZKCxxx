# ZKC21B-NAE4（122×250 四色）移植说明（已跑通）

> 目标板：ZKONG **ZKC21B-NAE4**，OM6626B + **122×250** 四色墨水屏（JD79661 兼容）
> 结论：屏幕已正常驱动，文字横平竖直、整屏铺满

---

## 1. 最终参数（关键）

| 参数 | 值 | 说明 |
|---|---|---|
| 可见分辨率 | **122 × 250** | 面板实际显示区 |
| 控制器 RAM 行宽 | **128 像素（32 字节）** | `0x61` 命令必须发 128，否则数据错位 |
| 主机帧格式 | **7,625 字节** = 122×250÷4 | 上位机按连续 2bpp 发送 |
| 面板缓冲 | **8,000 字节** = 32×250 | 每行补齐到 32 字节后再送屏 |
| 颜色 | 黑/白/黄/红，2 bit/像素 | 高 2 位为最左像素 |

### 踩过的三个坑

1. **122 不能被 4 整除**：主机 30.5 字节/行，控制器按 32 字节/行取数 → 每行错位，越错越斜。
2. **只改数据步长不够**：`0x61` 分辨率寄存器也必须报 **128**（控制器 RAM 宽），否则它仍按 122 解析，一样错位。
3. **必须重打包**：上位机发的是连续 7,625 字节，刷屏前要逐像素展开成 8,000 字节的面板格式（`repack_panel_frame()`）。

---

## 2. 代码改动

| 文件 | 改动 |
|---|---|
| `targets/om6626/src/od_port.h` | 新增 `OD_STRIDE=128`、`OD_PANEL_BYTES=8000`；`OD_IMAGE_BYTES` 保持主机格式 7,625；`OD_WIDTH/HEIGHT=122/250` |
| `targets/om6626/src/panel.c` | `0x61` 参数由 `OD_WIDTH` 改为 `OD_STRIDE`（发 128,250） |
| `targets/om6626/src/boot.c` | 开机画面按 122×250 重排；`fill()` 用 `OD_STRIDE` 寻址；二维码位置参数化 |
| `targets/om6626/src/protocol.c` | 新增 `panel_frame[8000]` 与 `repack_panel_frame()`；`begin_refresh()` 与 `od_show_boot_banner()` 改用面板缓冲 |
| `tools/flash.py` | 5 处刷机兼容补丁（见第 5 节） |

---

## 3. 构建

```powershell
cd D:\Seafile\OM6626B\.toolchain
python build_win.py --i2c 1
```

产物：`OpenDisplay-OM6626B\targets\om6626\build\i2c1\`

---

## 4. 刷机

监听（免型号检查的 tcl）：

```powershell
cd D:\Seafile\OM6626B\OpenDisplay-OM6626B
openocd -f tools/openocd/cmsisdap.cfg -f tools/openocd/hold.tcl -f tools/openocd/om26-debug-profile.tcl `
  -c "bindto 127.0.0.1" -c "tcl port 6666" -c "telnet port disabled" -c "gdb port disabled" `
  -c "set om26_uart keep" -c "adapter speed 1000" -c init `
  -f "D:/Seafile/OM6626B/.toolchain/apply-profile-zkc21b.tcl"
```

写入：

```powershell
cd D:\Seafile\OM6626B
$env:OD_SKIP_BACKUP='1'
python flash_win.py --image-dir "D:\Seafile\OM6626B\backup\variants\122x250_final" --write
```

> 如果原厂固件在跑（SWD 被复用），把 **BOOT 接 GND 再上电**，或用 `.toolchain\flash_retry.ps1` 循环等待。

---

## 5. `tools/flash.py` 的 5 处补丁

1. `reg xPSR` → `reg xpsr`（OpenOCD 0.12 小写）；
2. 进 RAM loader 前先 `halt`；
3. 轮询 DHCSR 替代 `wait_halt`（避免 loader 抢跑导致超时）；
4. `check_board` 接受 `ZKC21B-NAE4`；
5. `OD_SKIP_BACKUP=1` 可跳过每次刷写前的 1 MiB 备份。

---

## 6. 产物

| 路径 | 说明 |
|---|---|
| `backup\ZKC21B-NAE4_factory_1MiB.bin` | 出厂整片备份（SHA-256 `7ceacce3…`） |
| `backup\variants\factory_restore` | 出厂应用段还原包（可直接 `--write`） |
| `backup\variants\122x250_hres128` | 验证成功的第一版（测试图） |
| `backup\variants\122x250_final` | **正式版**：正常开机画面 + BLE 传图重打包 |
| `backup\variants\zkc21b_port.patch` | 全部改动 diff |

---

## 7. 待验证

- BLE 广播 `OD-ZKC21B` 是否正常；
- 通过 OpenDisplay Toolbox / py-opendisplay 上传一张 122×250 图片，确认 `repack_panel_frame()` 的行展开正确（如果出现斜纹，说明上位机其实按行补齐发图，把 repack 的源步长从 122 改成 124/128 即可）。
