import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("volatile uint32_t vbat_boot_cfg0, vbat_boot_cfg2, vbat_boot_ch1, vbat_boot_daif;",
            "volatile uint32_t vbat_boot_cfg0, vbat_boot_cfg2, vbat_boot_ch1, vbat_boot_daif;\nvolatile int16_t gpio2_raw;")
t=t.replace("    vbat_boot_daif = *(volatile uint32_t *)0x400A0000u;","""    vbat_boot_daif = *(volatile uint32_t *)0x400A0000u;

    /* 对照实验：同一 ADC 读悬空的 GPIO2，验证前端是否工作 */
    drv_adc_config_t cfg2 = {
        .channel = ADC_CH_GPIO2,
        .mode = ADC_MODE_SINGLE,
        .gain = ADC_GAIN_1_3,
    };
    drv_adc_init(&cfg2);
    int16_t g2 = 0;
    if (drv_adc_read(ADC_CH_GPIO2, &g2, 1) == OM_ERROR_OK) gpio2_raw = g2;""")
p.write_text(t,encoding="utf-8")
print("gpio2 control probe added")
