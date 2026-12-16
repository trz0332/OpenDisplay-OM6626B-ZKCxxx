import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
start=t.find("    /* 每秒采样一次电压")
if start!=-1:
    end=t.find("    if (!cal_wake) return;", start)
    t=t[:start]+t[end:]
# 系数回到 228（3.3V 时 code 约 825~898，取中值）
t=t.replace("code12 * 3600u * 209u / (2048u * 100u)","code12 * 3600u * 222u / (2048u * 100u)")
p.write_text(t,encoding="utf-8")
print("continuous sampling removed, coef 222")
