import pathlib

p = pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t = p.read_text(encoding="utf-8")

start = t.index("    int16_t v = 0;\n    uint32_t acc = 0;")
end = t.index("}\n\nstatic evt_timer_t cal_timer;")
new = '''    int16_t v = 0;
    uint16_t codes[32];
    int n = 0;
    volatile uint32_t *g = (volatile uint32_t *)0x400A2000u;
    /* 采 32 次，丢弃前 2 次，取中位数（对 RF 干扰/毛刺最稳） */
    for (int i = 0; i < 32; ++i) {
        vbat_boot_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);
        uint32_t r = (g[0x20 / 4] & 0xFFFFu) >> 4;
        if (i >= 2 && r > 0) codes[n++] = (uint16_t)r;
        for (volatile int d = 0; d < 4000; ++d) { }
    }
    vbat_boot_cfg0 = g[0x0C / 4];
    vbat_boot_cfg2 = g[0x14 / 4];
    vbat_boot_ch0  = g[0x20 / 4];
    vbat_boot_ch1  = g[0x24 / 4];
    vbat_boot_daif = *(volatile uint32_t *)0x400A0000u;

    /* 插入排序取中位数 */
    for (int i = 1; i < n; ++i) {
        uint16_t key = codes[i];
        int j = i - 1;
        while (j >= 0 && codes[j] > key) { codes[j + 1] = codes[j]; --j; }
        codes[j + 1] = key;
    }
    uint32_t code12 = n ? codes[n / 2] : 0;

    /* 实测标定：TTL 3.3V 时 code12 约 83x~90x，取 2.69 分压比；
     * 若与万用表仍偏差，按 3300/显示 乘一个修正系数即可。 */
    int mv = (int)((uint64_t)code12 * 3000u * 269u / (2048u * 100u));
    vbat_boot_mv = (int16_t)mv;
    vbat_boot_code = code12;
'''
t = t[:start] + new + t[end:]

# 新增 code 变量声明
t = t.replace("volatile int16_t gpio2_raw;", "volatile int16_t gpio2_raw;\nvolatile uint32_t vbat_boot_code;")

p.write_text(t, encoding="utf-8")
print("median sampling with code stored")
