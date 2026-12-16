import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("static int16_t adc_temp;","static int16_t adc_temp;\nstatic uint32_t adc_raw;\nstatic uint32_t adc_cfg2;")
t=t.replace("    adc_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);\n    if (adc_err == 0) adc_temp = v;",
"""    adc_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);
    if (adc_err == 0) adc_temp = v;
    {
        volatile uint32_t *g = (volatile uint32_t *)0x400A2000u;
        adc_raw = g[0x24 / 4];
        adc_cfg2 = g[0x14 / 4];
    }""")
# display: R raw / F cfg2 low byte
start=t.index('    cal_temp_probe();')
end=t.index('    last_day = days;')
new='''    cal_temp_probe();
    {
        char tb[20];
        int n = 0;
        tb[n++] = 'R';
        uint32_t r = adc_raw & 0xffffu;
        tb[n++] = "0123456789ABCDEF"[(r >> 12) & 15];
        tb[n++] = "0123456789ABCDEF"[(r >> 8) & 15];
        tb[n++] = "0123456789ABCDEF"[(r >> 4) & 15];
        tb[n++] = "0123456789ABCDEF"[r & 15];
        tb[n++] = ' ';
        tb[n++] = 'F';
        tb[n++] = "0123456789ABCDEF"[(adc_cfg2 >> 4) & 15];
        tb[n++] = "0123456789ABCDEF"[adc_cfg2 & 15];
        tb[n++] = ' ';
        tb[n++] = 'V';
        int mv2 = adc_temp;
        if (mv2 < 0) { tb[n++] = '-'; mv2 = -mv2; }
        tb[n++] = (char)('0' + (mv2 / 1000) % 10);
        tb[n++] = (char)('0' + (mv2 / 100) % 10);
        tb[n++] = (char)('0' + (mv2 / 10) % 10);
        tb[n++] = (char)('0' + mv2 % 10);
        tb[n] = 0;
        draw_ascii(169, 110, 1, tb);
    }

'''
t=t[:start]+new+t[end:]
p.write_text(t,encoding="utf-8")
print("raw+cfg2 display")
