import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
c=repo/"targets/om6626/src/cal_page.c"
t=c.read_text(encoding="utf-8")
# drop probe function
s=t.find("static int16_t adc_temp;")
if s!=-1:
    e=t.find("uint32_t cal_epoch(uint32_t now)", s)
    t=t[:s]+t[e:]
# drop probe call + raw display block
s=t.find("    cal_temp_probe();")
if s!=-1:
    e=t.find("    last_day = days;", s)
    t=t[:s]+'    draw_ascii(171, 108, 1, "BATT");\n\n'+t[e:]
c.write_text(t,encoding="utf-8")

m=repo/"targets/om6626/src/main.c"
u=m.read_text(encoding="utf-8")
if "drv_pmu_32k_enable_in_deep_sleep" not in u:
    u=u.replace('#include "pm.h"','#include "pm.h"\n#include "drv_pmu.h"')
    u=u.replace("    drv_wdt_init(0);\n    board_init();","    drv_wdt_init(0);\n    board_init();\n    drv_pmu_32k_enable_in_deep_sleep(true);   /* keep 32K in deep sleep: BLE + timer wake */")
m.write_text(u,encoding="utf-8")
print("adc removed, 32k kept")
