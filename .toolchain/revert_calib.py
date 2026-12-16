import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
new='''    if (!adc_ready) {
        drv_adc_config_t cfg = {
            .channel = ADC_CH_VBAT,
            .mode = ADC_MODE_SINGLE,
            .gain = ADC_GAIN_1,
        };
        drv_adc_init(&cfg);
        adc_ready = true;
    }'''
start=t.index("    if (!adc_ready) {")
end=t.index("    int16_t mv = 0;", start)
t=t[:start]+new+"\n"+t[end:]
p.write_text(t,encoding="utf-8")
print("reverted calib patch")
