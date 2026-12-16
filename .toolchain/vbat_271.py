import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("code12 * 3000u * 269u / (2048u * 100u)","code12 * 3000u * 271u / (2048u * 100u)")
p.write_text(t,encoding="utf-8")
print("factor 271 (calibrated to 3.30V)")
