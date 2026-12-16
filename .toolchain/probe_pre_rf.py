import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
t=t.replace("    od_show_boot_banner(address, board_now());\n    cal_vbat_probe_boot();","    od_show_boot_banner(address, board_now());")
t=t.replace("    drv_rf_init();","    cal_vbat_probe_boot();   /* 在射频启动前采样，ADC 才稳定 */\n    drv_rf_init();")
p.write_text(t,encoding="utf-8")
print("probe before rf init")
