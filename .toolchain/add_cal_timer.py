import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
if '#include "evt_timer.h"' not in t:
    t=t.replace('#include "evt.h"','#include "evt.h"\n#include "evt_timer.h"')
if 'cal_wake' not in t:
    t=t.replace('static bool load_address(uint8_t address[6])','static evt_timer_t cal_wake;\nstatic void cal_wake_cb(evt_timer_t *t, void *p) { (void)t; (void)p; }\n\nstatic bool load_address(uint8_t address[6])')
    t=t.replace('    evt_timer_init();','    evt_timer_init();\n    evt_timer_set(&cal_wake, 60000u, EVT_TIMER_REPEAT, cal_wake_cb, 0);')
p.write_text(t,encoding="utf-8")
print("timer added")
