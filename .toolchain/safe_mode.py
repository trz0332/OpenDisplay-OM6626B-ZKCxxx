import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
# strip ALL adc code from cal_page.c
c=repo/"targets/om6626/src/cal_page.c"
t=c.read_text(encoding="utf-8")
s=t.find("static int16_t vbat_mv;")
if s!=-1:
    e=t.find("static evt_timer_t cal_timer;", s)
    t=t[:s]+t[e:]
s=t.find("    {\n        static bool probed;")
if s!=-1:
    e=t.find("    last_day = days;", s)
    t=t[:s]+'    draw_ascii(171, 108, 1, "BATT");\n\n'+t[e:]
t=t.replace('#include "drv_adc.h"\n','')
c.write_text(t,encoding="utf-8")

# no sleep at all: guarantee advertising/connectable
m=repo/"targets/om6626/src/main.c"
u=m.read_text(encoding="utf-8")
u=u.replace("""        if (!pending && !od_panel_busy()) {
            OM_CRITICAL_BEGIN();
            if (evt_get_all() == 0) pm_power_manage();
            OM_CRITICAL_END();
        }""","""        (void)pending;
        /* 暂不进入睡眠：保证蓝牙始终可连接（功耗优化后续再做） */""")
m.write_text(u,encoding="utf-8")
print("adc removed, sleep disabled")
