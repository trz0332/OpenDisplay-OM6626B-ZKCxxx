import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
c=repo/"targets/om6626/src/cal_page.c"
t=c.read_text(encoding="utf-8")
t=t.replace("    { static bool p; if (!p) { cal_vbat_probe_boot(); p = true; } }\n","")
c.write_text(t,encoding="utf-8")
m=repo/"targets/om6626/src/main.c"
u=m.read_text(encoding="utf-8")
if "cal_vbat_probe_boot();" not in u:
    u=u.replace("    od_show_boot_banner(address, board_now());","    od_show_boot_banner(address, board_now());\n    cal_vbat_probe_boot();")
m.write_text(u,encoding="utf-8")
print("probe back at boot after banner")
