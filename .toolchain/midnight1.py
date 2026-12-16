import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/cal_page.c"
t=p.read_text(encoding="utf-8")
t=t.replace('#include "drv_adc.h"','#include "drv_adc.h"\n#include "evt_timer.h"')
t=t.replace("static int adc_err = -1;","static int adc_err = -1;\nstatic evt_timer_t cal_timer;\nstatic bool cal_wake;")
# add arm function before cal_set_time
t=t.replace("void cal_set_time(const uint8_t *d, uint32_t now)",'''static void cal_arm(uint32_t now)
{
    if (!time_valid) return;
    uint32_t epoch = cal_epoch(now);
    uint32_t sod = epoch % 86400u;
    uint32_t left = (sod < 60u) ? 86400u : (86400u - sod);   /* seconds to next midnight */
    uint32_t step = left > 3600u ? 3600u : left;             /* timer max ~18h; wake hourly */
    evt_timer_set(&cal_timer, step * 1000u, EVT_TIMER_ONE_SHOT,
                  (evt_timer_callback_t)(void (*)(void *))0, 0);
}

void cal_set_time(const uint8_t *d, uint32_t now)''')
p.write_text(t,encoding="utf-8")
print("stub")
