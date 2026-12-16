import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/od_port.h")
t=p.read_text(encoding="utf-8")
t=t.replace("#define OD_FW_PATCH 13","#define OD_FW_PATCH 14")
p.write_text(t,encoding="utf-8")
print("version -> 0.1.14")
