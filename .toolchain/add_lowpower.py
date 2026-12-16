import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
t=t.replace('#include "calendar.h"','#include "calendar.h"\n#include "evt_timer.h"')
t=t.replace("static uint32_t next_refresh;","static uint32_t next_refresh;\nstatic evt_timer_t minute_timer;\nstatic volatile bool minute_flag;")
t=t.replace("void clock_init(void)\n{","""static void on_minute(evt_timer_t *timer, void *param)
{
    (void)timer;
    (void)param;
    minute_flag = true;
}

void clock_init(void)
{""")
t=t.replace("""    time_valid = false;
    force_refresh = true;
    next_refresh = board_now();""","""    time_valid = false;
    force_refresh = true;
    next_refresh = board_now();
    evt_timer_set(&minute_timer, 60000u, EVT_TIMER_REPEAT, on_minute, 0);""")
t=t.replace("""    if (force_refresh || (int32_t)(now - next_refresh) >= 0) {
        force_refresh = false;
        next_refresh = now + OD_TICKS(60000u);   /* one full refresh per minute */
        render();
    }""","""    if (force_refresh || minute_flag || (int32_t)(now - next_refresh) >= 0) {
        force_refresh = false;
        minute_flag = false;
        next_refresh = now + OD_TICKS(60000u);   /* one full refresh per minute */
        render();
    }""")
p.write_text(t,encoding="utf-8")
print("low-power timer added")
