import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")
t=t.replace("        const d = (x2 * W + y2) * 4;       // 竖版：row=y2, col=x2",
            "        const d = (y2 * W + x2) * 4;       // 竖版：row=y2, col=x2 -> index=row*W+col")
p.write_text(t,encoding="utf-8")
print("portrait index fixed")
