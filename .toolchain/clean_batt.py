import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace('#include "drv_adc.h"\n','')
for v in ["static bool adc_ready;\n","static int batt_err;\n","static int16_t batt_temp;\n"]:
    t=t.replace(v,"")
start=t.find("    {\n        uint16_t mv = cal_battery_mv();")
if start!=-1:
    end=t.index("    }\n\n    last_day = days;", start)+len("    }\n")
    t=t[:start]+'    draw_ascii(175, 108, 1, "BATT");\n'+t[end:]
p.write_text(t,encoding="utf-8")
print("cleaned")
