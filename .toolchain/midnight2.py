import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/cal_page.c"
t=p.read_text(encoding="utf-8")
start=t.index("static void cal_arm(uint32_t now)")
end=t.index("void cal_set_time(const uint8_t *d, uint32_t now)")
new='''static void cal_timer_cb(evt_timer_t *timer, void *param)
{
    (void)timer;
    (void)param;
    cal_wake = true;
}

static void cal_arm(uint32_t now)
{
    if (!time_valid) return;
    uint32_t sod = cal_epoch(now) % 86400u;
    uint32_t left = (sod < 60u) ? 86400u : (86400u - sod);   /* seconds to next midnight */
    uint32_t step = left > 3600u ? 3600u : left;             /* hourly chunks: timer max ~18h */
    evt_timer_set(&cal_timer, step * 1000u, EVT_TIMER_ONE_SHOT, cal_timer_cb, 0);
}

'''
t=t[:start]+new+t[end:]
# arm after time set
t=t.replace("    time_valid = true;\n    last_day = -1;","    time_valid = true;\n    last_day = -1;\n    cal_arm(now);")
# arm after calendar render
t=t.replace("    mode = m;\n    if (mode == 1) cal_render(now);","    mode = m;\n    if (mode == 1) { cal_render(now); cal_arm(now); }")
# cal_tick uses wake flag + re-arm
start=t.index("void cal_tick(uint32_t now)")
new_tick='''void cal_tick(uint32_t now)
{
    if (!cal_wake) return;
    cal_wake = false;
    if (mode != 1 || !time_valid) return;
    if (od_panel_busy()) { cal_arm(now); return; }
    int32_t day = (int32_t)(cal_epoch(now) / 86400u);
    if (day != last_day) cal_render(now);
    cal_arm(now);          /* next wake: still to midnight, or +24h after it */
}
'''
t=t[:start]+new_tick
p.write_text(t,encoding="utf-8")

m=repo/"targets/om6626/src/main.c"
s=m.read_text(encoding="utf-8")
s=s.replace("static evt_timer_t cal_wake;\nstatic void cal_wake_cb(evt_timer_t *t, void *p) { (void)t; (void)p; }\n\n","")
s=s.replace("    evt_timer_init();\n    evt_timer_set(&cal_wake, 60000u, EVT_TIMER_REPEAT, cal_wake_cb, 0);","    evt_timer_init();")
m.write_text(s,encoding="utf-8")
print("midnight scheduling done")
