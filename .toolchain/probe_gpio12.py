import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("        .channel = ADC_CH_VBAT,","        .channel = ADC_CH_GPIO12,")
t=t.replace("drv_adc_read(ADC_CH_VBAT, &v, 1)","drv_adc_read(ADC_CH_GPIO12, &v, 1)")
t=t.replace("    drv_adc_init(&cfg);","    DRV_PIN_MUX_SET(12, PINMUX_PAD12_INPUT_MODE_CFG);\n    drv_adc_init(&cfg);")
t=t.replace('''    /* 实测标定：TTL 3.3V 时 code12 约 83x~90x，取 2.69 分压比；
     * 若与万用表仍偏差，按 3300/显示 乘一个修正系数即可。 */
    int mv = (int)((uint64_t)code12 * 3000u * 271u / (2048u * 100u));''',
'''    /* 直连 VCC 读 GPIO12：1/3 增益、内部 1.2V 基准，满量程 3.6V。
     * 先按理论 3600/2048 换算，实测后再修正系数。 */
    int mv = (int)((uint64_t)code12 * 3600u / 2048u);''')
p.write_text(t,encoding="utf-8")
print("probe -> GPIO12 direct")
