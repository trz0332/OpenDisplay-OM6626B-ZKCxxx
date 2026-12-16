import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")
t=t.replace("        const s = (y2 * LW + x2) * 4;      // 横版：x=y2, y=x2",
            "        const s = (x2 * LW + y2) * 4;      // 横版: lx=y2, ly=x2 -> index=ly*LW+lx")
p.write_text(t,encoding="utf-8")
print("transpose index fixed")
