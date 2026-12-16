import pathlib
src=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src")
p=src/"panel.c"
t=p.read_text(encoding="utf-8")
t=t.replace("uint16_t count = OD_IMAGE_BYTES - written;","uint16_t count = OD_PANEL_BYTES - written;")
t=t.replace("if (written == OD_IMAGE_BYTES) {","if (written == OD_PANEL_BYTES) {")
p.write_text(t,encoding="utf-8")
h=src/"od_port.h"
u=h.read_text(encoding="utf-8")
u=u.replace("OD_X_OFFSET = 6,","OD_X_OFFSET = 0,")
u=u.replace("#define OD_FW_PATCH 10","#define OD_FW_PATCH 11")
h.write_text(u,encoding="utf-8")
print([l.strip() for l in t.splitlines() if "OD_PANEL_BYTES" in l])
