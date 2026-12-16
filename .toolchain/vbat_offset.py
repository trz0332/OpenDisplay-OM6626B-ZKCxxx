import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
old="    int mv = (int)((uint64_t)code12 * 3600u * 228u / (2048u * 100u));"
new="""    /* 实测存在约 +300mV 固定偏移（3.3V 读 3.6V、3.0V 读 3.3V），
     * 扣除后再输出。 */
    int mv = (int)((uint64_t)code12 * 3600u * 228u / (2048u * 100u)) - 300;
    if (mv < 0) mv = 0;"""
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
print("offset -300mV")
