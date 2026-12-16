import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace(".channel = ADC_CH_TEMPERATURE,",".channel = ADC_CH_VBAT,")
t=t.replace("adc_err = (int)drv_adc_read(ADC_CH_TEMPERATURE, &v, 1);","adc_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);")
p.write_text(t,encoding="utf-8")
print("switched to VBAT probe")
