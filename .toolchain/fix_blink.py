import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")
t=t.replace("pat[1] = color; pat[2] = 0x51;","pat[1] = color; pat[2] = 0x3f;")
p.write_text(t,encoding="utf-8")
print("blink 15x10ms on / 300ms off")
