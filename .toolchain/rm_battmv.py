import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t="\n".join(l for l in t.splitlines() if "batt_mv" not in l)+"\n"
p.write_text(t,encoding="utf-8")
print("removed batt_mv")
