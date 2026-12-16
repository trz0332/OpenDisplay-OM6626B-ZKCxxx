import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/protocol.c")
t=p.read_text(encoding="utf-8")
if "void od_image_save(void);" not in t:
    i=t.index("#include")
    t=t[:i]+"void od_image_save(void);\n"+t[i:]
p.write_text(t,encoding="utf-8")
print("prototype added")
