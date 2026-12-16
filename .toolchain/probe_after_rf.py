import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
t=t.replace("    cal_vbat_probe_boot();   /* 在射频启动前采样，ADC 才稳定 */\n    drv_rf_init();","    drv_rf_init();")
t=t.replace("    __enable_irq();","    __enable_irq();\n    cal_vbat_probe_boot();   /* 射频/时钟就绪后再采样 */")
p.write_text(t,encoding="utf-8")
print("probe after rf+ble init")
