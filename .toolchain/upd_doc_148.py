import pathlib

p = pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_移植总结.md")
t = p.read_text(encoding="utf-8")

section = """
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
- 若 NVDS 被写坏（例如把图片存进 NVDS），地址会重新生成、名字随之改变——
  这也是“设备名突然变了”的根因，NVDS 存图已停用。

#### 14.8.3 电压采样位置：开机采一次

采样放在 `main()` 里开机画面之后：

```c
od_show_boot_banner(address, board_now());
cal_vbat_probe_boot();
```

**不要放在日历渲染里**：实测放在首次渲染时读到的是残留通道数据（约 13300 → 1.34 V），
放在开机时稳定得到 32480 → **3.27 V**。

采样后同时取 CH_0 / CH_1，选非零的那个：

```c
uint32_t raw = vbat_boot_ch1 ? vbat_boot_ch1 : vbat_boot_ch0;
uint16_t mv  = (uint16_t)((uint64_t)raw * 3300u / 32768u);
```

电压同时写入 MSD（10 mV 单位，第 9 位放 status bit0），手机/HA 可读：

```
low = mv/10 & 0xFF, status.bit0 = (mv/10) >> 8
例：3270 mV -> low=0x47, status.bit0=1 -> raw=327 -> 3270 mV
```

"""

if "### 14.8 BLE 身份" not in t:
    t = t.rstrip() + "\n" + section

# 在 14.5 末尾加一句指向 14.8
t = t.replace(
    "#### 关于 `drv_adc.c` 的改动",
    "> 采样位置与 MSD 编码见 **14.8.3**；不要在日历渲染时采样（会读到残留值，显示 1.34 V）。\n\n#### 关于 `drv_adc.c` 的改动",
)

p.write_text(t, encoding="utf-8")
print("14.8 added; lines:", len(t.splitlines()))
