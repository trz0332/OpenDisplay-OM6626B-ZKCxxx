import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
m=repo/"targets/om6626/src/main.c"
t=m.read_text(encoding="utf-8")
t=t.replace("    cal_vbat_probe_boot();   /* 放到 BLE 启动之后，避免 ADC 阻塞导致广播起不来 */\n","")
m.write_text(t,encoding="utf-8")
c=repo/"targets/om6626/src/cal_page.c"
u=c.read_text(encoding="utf-8")
if "cal_vbat_probe_boot();" not in u.split("void cal_render")[1]:
    u=u.replace("void cal_render(uint32_t now)\n{","void cal_render(uint32_t now)\n{\n    { static bool p; if (!p) { cal_vbat_probe_boot(); p = true; } }")
c.write_text(u,encoding="utf-8")
print("probe removed from boot, moved into render")
