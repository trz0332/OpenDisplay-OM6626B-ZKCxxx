import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("static void cal_timer_cb(evt_timer_t *timer, void *param)","static evt_timer_t cal_timer;\nstatic bool cal_wake;\n\nstatic void cal_timer_cb(evt_timer_t *timer, void *param)",1)
p.write_text(t,encoding="utf-8")
print("decls restored")
