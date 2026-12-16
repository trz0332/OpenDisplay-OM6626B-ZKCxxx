import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("code12 * 3600u * 228u / (2048u * 100u)","code12 * 3600u * 209u / (2048u * 100u)")
t=t.replace("mv = code12 * 3600 * 228 / (2048 * 100)   →  825 -> 3300mV","mv = code12 * 3600 * 209 / (2048 * 100)   →  898 -> 3300mV")
p.write_text(t,encoding="utf-8")
print("coefficient -> 209 (calibrated at ~898 codes @3.3V)")
