import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
old="        int mv = (int)((uint64_t)raw * 3300u / 32768u);"
new="""        /* VBAT 引脚内部有 ~1/2.47 分压：raw 对应 Vbat/2.47。
         * 满量程 3300mV，故 mv = raw * 3300 * 247 / (32768 * 100)。 */
        int mv = (int)((uint64_t)raw * 3300u * 247u / (32768u * 100u));"""
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
print("divider ratio 2.47 applied")
