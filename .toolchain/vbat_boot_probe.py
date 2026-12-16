import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
# 1) 恢复原来的睡眠逻辑
m=repo/"targets/om6626/src/main.c"
u=m.read_text(encoding="utf-8")
u=u.replace("""        (void)pending;
        /* 暂不进入睡眠：保证蓝牙始终可连接（功耗优化后续再做） */""","""        if (!pending && !od_panel_busy()) {
            OM_CRITICAL_BEGIN();
            if (evt_get_all() == 0) pm_power_manage();
            OM_CRITICAL_END();
        }""")
m.write_text(u,encoding="utf-8")

# 2) 开机时做一次 VBAT 探测（不依赖 BLE / 日历渲染）
c=repo/"targets/om6626/src/cal_page.c"
t=c.read_text(encoding="utf-8")
if "cal_vbat_probe_boot" not in t:
    t=t.replace('#include "evt_timer.h"','#include "evt_timer.h"\n#include "drv_adc.h"')
    t=t.replace("static evt_timer_t cal_timer;",'''volatile int16_t vbat_boot_mv;
volatile int vbat_boot_err;
volatile uint32_t vbat_boot_cfg0, vbat_boot_cfg2, vbat_boot_ch1, vbat_boot_daif;

void cal_vbat_probe_boot(void)
{
    drv_adc_config_t cfg = {
        .channel = ADC_CH_VBAT,
        .mode = ADC_MODE_SINGLE,
        .gain = ADC_GAIN_1_SEL_VREF_0,
        .sampling_cycles = ADC_SAMPLING_CYCLES_128,
        .sum_num = ADC_SUM_NUM_256,
    };
    drv_adc_init(&cfg);
    /* DAIF PD_CFG0: bit5 INPUT_SELN_VBAT=0, bit21 CALI_EN_VBAT=1 */
    *(volatile uint32_t *)0x400A0000u = (*(volatile uint32_t *)0x400A0000u & ~(1u << 5)) | (1u << 21);
    int16_t v = 0;
    vbat_boot_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);
    vbat_boot_mv = (int16_t)v;
    volatile uint32_t *g = (volatile uint32_t *)0x400A2000u;
    vbat_boot_cfg0 = g[0x0C / 4];
    vbat_boot_cfg2 = g[0x14 / 4];
    vbat_boot_ch1  = g[0x24 / 4];
    vbat_boot_daif = *(volatile uint32_t *)0x400A0000u;
}

static evt_timer_t cal_timer;''')
c.write_text(t,encoding="utf-8")

m=repo/"targets/om6626/src/main.c"
u=m.read_text(encoding="utf-8")
if "cal_vbat_probe_boot" not in u:
    u=u.replace('#include "cal_page.h"','#include "cal_page.h"\nextern void cal_vbat_probe_boot(void);')
    u=u.replace("    drv_pmu_32k_enable_in_deep_sleep(true);","    drv_pmu_32k_enable_in_deep_sleep(true);\n    cal_vbat_probe_boot();")
m.write_text(u,encoding="utf-8")
print("sleep restored, boot probe added")
