import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("uint16_t cal_battery_mv(void)","extern volatile int16_t vbat_boot_mv;\n\nuint16_t cal_battery_mv(void)",1)
p.write_text(t,encoding="utf-8")
print("extern added")
