# V16 — 电压采样修复（2026-12-10，已在 ZKC21B-NAE4 上实测验证）

## 背景

用户实测：**Pin30 = GPIO12/ADC06 直接接 VCC**，只挂一颗对地电容，没有外部分压。
旧固件只在**开机采一次**，而且采完不等稳、换算系数是凑的，所以显示值从开机起就是错的、
之后再也不变。

## 实测标定（SWD 直读 + 万用表对照）

| 项目 | 值 |
|---|---|
| VCC（万用表，CR2032） | **3.00 V** |
| `GPADC.CH_0_DATA`（GPIO12） | `0x3390` = 13200（另一次 13224） |
| `GPADC.CH_0_DATA`（内部 VBAT） | 13224（Pin30 == VCC，两路同值 → 通路正常） |
| `ADC_DBG0` | `0x00010009`：`CH_ID_SMP=9`、`DATA_RDY_VECT`=bit9 |
| 换算 | **13200 码 = 3000 mV → 0.2269 mV/码**（满量程 ≈ 14.9 V） |

刷入本镜像后 SWD 读回：`vbat_boot_code=0x3390`、`vbat_boot_mv=0x0BB2=2994 mV`、
`vbat_use_alt=0`，两次复位重测一致。

## 根因（四个）

1. **ADC 上电没等稳就采**：`drv_adc_init()` 后立刻转换，头几十毫秒偏低；旧固件只采一次，
   于是整个会话都是那个错值。
2. **换算系数是凑的**：`code12 * 3600 * 209/(2048*100)` 只在 3.3 V 附近近似成立。
3. **`drv_adc_read()` 的 mV 不能用**：它按 `raw*1000/2048` 换算，和实测差 ~2.2 倍。
4. **`DAIF.PD_CFG0` bit21 `CALI_EN_VBAT` 复位为 1**：输入被切到内部基准，读到固定值。

另外补了 pad 配置（`PINMUX_PAD12_INPUT_MODE_CFG` + `PMU_PIN_MODE_FLOAT`），
只写 pinmux 不设高阻会把输入拉偏。

## 寄存器/通道行为（实测）

- 数据按**序列槽位**写：单通道结果在 `CH_0_DATA`（`0x400A2020`）；
  而 `ADC_DBG0.CH_ID_SMP` / `DATA_RDY_VECT` 用**通道号**（GPIO12 → bit9）。
  固件现在两者交叉确认，取不到再按通道号/CH_0 兜底。
- `CHx_DATA` 16 位、低 4 位小数（12 位码 = `raw >> 4`）。
- 目标配置：`ADC_CFG0=0x431`、`ADC_CFG2=0x2401`、`CALI_CFG=0x80000000`、
  `DAIF.PD_CFG0=0x0100FEDF`。

## 固件改动

- `cal_page.c`：重写 `cal_vbat_probe_boot()` / `vbat_sample()`
  - pad12 → 模拟输入 + FLOAT；
  - 上电等 100 ms；丢前 4 次转换、取 8 次中位数；
  - `mv = raw * 3000 / 13224`；
  - GPIO12 读到 <1.68 V 时自动切内部 `ADC_CH_VBAT` 通道；
  - `cal_battery_poll()`：主循环每 30 s 重采（BLE MSD 用）；
  - `CAL_VBAT_DEBUG_RAW=1` 时日历页显示 `2.99V 3390`。
- `cal_page.h` / `main.c`：新增并调用 `cal_battery_poll()`。

## 产物

- `opendisplay-zkc26b-nae4.bin`：**171,192 B**，i2c0 变体（无 NFC），通过写入器范围校验
  （应用区上限 172,032 B，余量 840 B）。
- `i2c1`（带 NFC）仍超出写入器上限（约 174 KB），与本次改动无关。

## 刷机（本板是 ZKC21B-NAE4，不是 ZKC26B）

仓库自带的 `tools/openocd/apply-profile.tcl` 会因板型不匹配拒绝，改用
`.toolchain/apply-profile-zkc21b.tcl`：

```
openocd -f tools/openocd/cmsisdap.cfg -f tools/openocd/hold.tcl \
  -f tools/openocd/om26-debug-profile.tcl -c "bindto 127.0.0.1" -c "tcl_port 6666" \
  -c "telnet_port disabled" -c "gdb_port disabled" -c "set om26_uart keep" \
  -c "adapter speed 1000" -c init \
  -f D:/Seafile/OM6626B/.toolchain/apply-profile-zkc21b.tcl
# 另一个终端
python flash_win.py --image-dir D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\i2c0 --write --reset
```

## 验证

1. 万用表量 VCC（Pin24 / 电池两端），对比日历页电压与 BLE MSD，应一致；
2. 换供电电压（3.0 V ↔ 3.3 V）后重测，读数应跟着变（旧固件不会变）；
3. 若换芯片/换板后有固定比例偏差，改 `VBAT_MV_NUM`/`VBAT_MV_DEN` 或 `VBAT_TRIM_PM`。
