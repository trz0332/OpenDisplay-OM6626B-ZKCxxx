import pathlib
import re

p = pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_移植总结.md")
t = p.read_text(encoding="utf-8")

new = """### 14.5 电池电压：内部 VBAT 通道可用（已打通）

**结论：OM6626B 的内部 `ADC_CH_VBAT` 通道在这块板上是可用的，不需要外部电阻分压。**

#### 踩过的坑（两个，缺一不可）

1. **数据寄存器位置错误**
   单通道序列时，采样结果落在 **`CH_0_DATA`**；而 `drv_adc_read()` 按“通道位号”去读
   `CH_1_DATA`（VBAT 是 bit1），所以永远返回 0。必须自己读 `CH_0_DATA`。

2. **换算尺度错误**
   raw 是 **16 位、满量程 32768 ≈ 3.3 V**（1/3 增益档），不是驱动假设的 2048：
   ```c
   mv = raw * 3300 / 32768;
   ```

#### 实测寄存器证据（SWD 直读）

| 寄存器 | 值 | 含义 |
|---|---|---|
| `GPADC.ADC_CFG0` | `0x00000411` | bit4 `EN_SCALE`=1（1/3 增益）、bit5 `PD_VBAT_DET`=0（检测使能） |
| `GPADC.ADC_CFG2` | `0x00002005` | `SEQ_VECT`=2 → 序列选中 VBAT |
| `DAIF.PD_CFG0` | `0x0120FEDF` | bit5 `INPUT_SELN_VBAT`=0、bit21 `CALI_EN_VBAT`=1 |
| `GPADC.CH_0_DATA` | `0x7EB8` = 32440 | VBAT 原始码值 |
| `GPADC.CH_1_DATA` | `0` | 驱动读的就是它 → 所以恒为 0 |

换算：`32440 × 3300 / 32768 = 3266 mV ≈ 3.27 V`，与 TTL 3.3 V 供电一致。

#### 固件实现（`cal_page.c`）

```c
drv_adc_config_t cfg = {
    .channel = ADC_CH_VBAT,
    .mode = ADC_MODE_SINGLE,
    .gain = ADC_GAIN_1_3,
    .sampling_cycles = ADC_SAMPLING_CYCLES_128,
    .sum_num = ADC_SUM_NUM_256,
};
drv_adc_init(&cfg);

/* 关键：使能内部 VBAT 校准通路 */
*(volatile uint32_t *)0x400A0000u =
    (*(volatile uint32_t *)0x400A0000u & ~(1u << 5)) | (1u << 21);

drv_adc_read(ADC_CH_VBAT, &v, 1);                       /* 只用来触发采样 */
uint32_t raw = ((volatile uint32_t *)0x400A2000u)[0x20 / 4];  /* CH_0_DATA */
uint16_t mv  = (uint16_t)((uint64_t)raw * 3300u / 32768u);
```

日历右下角显示 `3.27V`；当前是**开机采样一次**（每次日历重绘时可改为重新采样）。

#### 校准建议

系数 `3300/32768` 是按 1/3 增益的理论值；若与万用表读数有偏差，用一次实测值做线性修正：

```
k = 万用表读数(mV) / 当前显示(mV)
mv_correct = mv * k
```

#### 关于 `drv_adc.c` 的改动

调试期间在 `.deps/.../drv_adc.c` 的 VBAT 分支加过一行标称系数兜底，**该改动已不再需要**，可还原为原始 SDK 代码（我们自己做的换算绕开了它）。

"""

t2 = re.sub(r"### 14\.5 电池电压：结论是不支持.*?(?=### 14\.6)", lambda m: new, t, count=1, flags=re.S)
if t2 == t:
    t2 = re.sub(r"### 14\.5[^\n]*\n.*?(?=### 14\.6)", lambda m: new, t, count=1, flags=re.S)
assert t2 != t, "section 14.5 not found"
p.write_text(t2, encoding="utf-8")
print("14.5 updated")
