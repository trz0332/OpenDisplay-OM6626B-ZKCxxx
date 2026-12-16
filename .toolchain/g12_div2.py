import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("code12 * 3600u * 222u / (2048u * 100u)","code12 * 3600u * 209u / (2048u * 100u)")
p.write_text(t,encoding="utf-8")
print("divider 2 assumed: coef 209")
