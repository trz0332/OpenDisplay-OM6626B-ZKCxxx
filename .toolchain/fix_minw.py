import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/墨水屏价签.html")
t=p.read_text(encoding="utf-8")
n=t.count("min-width:280px")
t=t.replace('style="flex:1;min-width:280px"','style="flex:1 1 100%;min-width:0"')
p.write_text(t,encoding="utf-8")
print("min-width replaced:", n)
