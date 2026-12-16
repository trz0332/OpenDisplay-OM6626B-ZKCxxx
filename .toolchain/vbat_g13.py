import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace(".gain = ADC_GAIN_1_SEL_VREF_0,",".gain = ADC_GAIN_1_3,")
p.write_text(t,encoding="utf-8")
print("gain 1/3 for VBAT")
