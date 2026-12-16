import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/od_port.h"
t=p.read_text(encoding="utf-8")
if "OD_X_OFFSET" not in t:
    t=t.replace("    OD_STRIDE = 124,","    OD_STRIDE = 124,\n    OD_X_OFFSET = 2,")
    p.write_text(t,encoding="utf-8")
b=repo/"targets/om6626/src/boot.c"
s=b.read_text(encoding="utf-8")
s=s.replace("(OD_HEIGHT - 1u - lx) * OD_STRIDE + ly","(OD_HEIGHT - 1u - lx) * OD_STRIDE + ly + OD_X_OFFSET")
b.write_text(s,encoding="utf-8")
pr=repo/"targets/om6626/src/protocol.c"
c=pr.read_text(encoding="utf-8")
c=c.replace("unsigned dst = (row * OD_STRIDE + col) * 2u;","unsigned dst = (row * OD_STRIDE + col + OD_X_OFFSET) * 2u;")
pr.write_text(c,encoding="utf-8")
print("x offset 2 applied")
