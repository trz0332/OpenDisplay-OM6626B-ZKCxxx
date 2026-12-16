import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
old='''    if (!adc_ready) {
        drv_adc_config_t cfg = {
            .channel = ADC_CH_VBAT,
            .mode = ADC_MODE_SINGLE,
            .gain = ADC_GAIN_1,
        };
        drv_adc_init(&cfg);
        adc_ready = true;
    }'''
new='''    if (!adc_ready) {
        /* 没有 CPFT 校准数据：交给驱动一份全零 flash 校准，强制走标称换算 */
        static drv_adc_flash_calib_t zero_calib;
        drv_adc_cpft_calib_t cp = { 0 };
        cp.flash = &zero_calib;
        drv_adc_control(ADC_CONTROL_SET_CALIB_PARAM, &cp);
        drv_adc_config_t cfg = {
            .channel = ADC_CH_VBAT,
            .mode = ADC_MODE_SINGLE,
            .gain = ADC_GAIN_1,
        };
        drv_adc_init(&cfg);
        adc_ready = true;
    }'''
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
print("nominal calibration path")
