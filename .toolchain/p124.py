import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/od_port.h"
t=p.read_text(encoding="utf-8")
t=t.replace("OD_STRIDE = 128,","OD_STRIDE = 124,")
p.write_text(t,encoding="utf-8")
print("stride=124")
