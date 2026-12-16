import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/od_port.h"
t=p.read_text(encoding="utf-8")
t=t.replace("OD_STRIDE = 124,","OD_STRIDE = 128,")
t=t.replace("OD_X_OFFSET = 2,","OD_X_OFFSET = 6,")
t=t.replace("OD_X_OFFSET = 0,","OD_X_OFFSET = 6,")
t=t.replace("#define OD_FW_PATCH 9","#define OD_FW_PATCH 10")
p.write_text(t,encoding="utf-8")
print([l.strip() for l in t.splitlines() if "OD_STRIDE" in l or "OD_X_OFFSET" in l or "OD_FW_PATCH" in l])
