import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
t=t.replace("    cal_vbat_probe_boot();   /* keep 32K in deep sleep: BLE + timer wake */\n","")
t=t.replace("    od_show_boot_banner(address, board_now());","    od_show_boot_banner(address, board_now());\n    cal_vbat_probe_boot();   /* 放到 BLE 启动之后，避免 ADC 阻塞导致广播起不来 */")
p.write_text(t,encoding="utf-8")
print("probe moved after BLE init")
