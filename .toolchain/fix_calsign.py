import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("if (d == mday) {","if (d == (int32_t)mday) {")
p.write_text(t,encoding="utf-8")
print("fixed")
