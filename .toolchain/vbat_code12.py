import pathlib

p = pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t = p.read_text(encoding="utf-8")

start = t.index("    int16_t v = 0;\n    uint32_t best = 0;")
end = t.index("}\n\nstatic evt_timer_t cal_timer;")
new = '''    int16_t v = 0;
    uint32_t acc = 0;
    int n = 0;
    volatile uint32_t *g = (volatile uint32_t *)0x400A2000u;
    /* 连采 8 次取平均：首次转换是残留值，丢弃 */
    for (int i = 0; i < 8; ++i) {
        vbat_boot_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);
        uint32_t r = g[0x20 / 4] & 0xFFFFu;
        if (i > 0 && r > 0) { acc += r; ++n; }
        for (volatile int d = 0; d < 20000; ++d) { }
    }
    vbat_boot_cfg0 = g[0x0C / 4];
    vbat_boot_cfg2 = g[0x14 / 4];
    vbat_boot_ch0  = g[0x20 / 4];
    vbat_boot_ch1  = g[0x24 / 4];
    vbat_boot_daif = *(volatile uint32_t *)0x400A0000u;

    /* ADC 数据是 16 位、低 4 位为小数：raw >> 4 得到 12 位码值，
     * 0..2048 对应 0..3000mV（1/3 增益，内部 1.2V 基准）。 */
    uint32_t raw16 = n ? (acc / (uint32_t)n) : 0;
    uint32_t code12 = raw16 >> 4;
    int mv = (int)((uint64_t)code12 * 3000u * 1043u / (2048u * 1000u));
    vbat_boot_mv = (int16_t)mv;
'''
t = t[:start] + new + t[end:]
p.write_text(t, encoding="utf-8")
print("12-bit code conversion with averaging")
