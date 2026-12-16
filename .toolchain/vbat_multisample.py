import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
old='''    int16_t v = 0;
    vbat_boot_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);
    vbat_boot_mv = (int16_t)v;
    volatile uint32_t *g = (volatile uint32_t *)0x400A2000u;'''
new='''    int16_t v = 0;
    uint32_t best = 0;
    volatile uint32_t *g = (volatile uint32_t *)0x400A2000u;
    /* 连采 4 次取最大值：首次转换常是残留/未建立的值 */
    for (int i = 0; i < 4; ++i) {
        vbat_boot_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);
        uint32_t r = g[0x20 / 4];
        if (r > best) best = r;
        for (volatile int d = 0; d < 20000; ++d) { }
    }
    vbat_boot_mv = (int16_t)v;'''
assert old in t
t=t.replace(old,new)
t=t.replace("        uint32_t raw = vbat_boot_ch1 ? vbat_boot_ch1 : vbat_boot_ch0;","        uint32_t raw = best ? best : (vbat_boot_ch1 ? vbat_boot_ch1 : vbat_boot_ch0);")
p.write_text(t,encoding="utf-8")
print("multi-sample max")
