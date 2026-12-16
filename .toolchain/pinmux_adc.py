import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace('#include "drv_adc.h"','#include "drv_adc.h"\n#include "drv_pinmux.h"')
t=t.replace("    drv_adc_init(&cfg2);","    drv_pin_mux_set(2, (pin_func_t)PINMUX_PAD2_INPUT_MODE_CFG);\n    drv_adc_init(&cfg2);")
p.write_text(t,encoding="utf-8")
print("pinmux PAD2 analog added")
