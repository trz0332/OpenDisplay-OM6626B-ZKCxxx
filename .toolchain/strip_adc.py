import pathlib,re
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
t=t.replace('#include "drv_adc.h"\n','')
t=t.replace("static int16_t battery_mv = 3000;\n","")
# remove adc helper functions
start=t.find("static void battery_init(void)")
end=t.find("static void render(void)")
if start!=-1 and end!=-1:
    t=t[:start]+t[end:]
t=t.replace("    battery_init();\n","")
p.write_text(t,encoding="utf-8")
print("adc code removed")
