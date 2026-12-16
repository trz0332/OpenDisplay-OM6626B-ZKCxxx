import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("        drv_adc_init(&cfg);\n        ready = true;",
"""        drv_adc_init(&cfg);
        /* DAIF.PD_CFG0: bit5 INPUT_SELN_VBAT=0, bit21 CALI_EN_VBAT=1 */
        *(volatile uint32_t *)0x400A0000u = (*(volatile uint32_t *)0x400A0000u & ~(1u << 5)) | (1u << 21);
        ready = true;""")
p.write_text(t,encoding="utf-8")
print("CALI_EN_VBAT set")
