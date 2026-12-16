import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
b=repo/"targets/om6626/src/ble.c"
t=b.read_text(encoding="utf-8")
t=t.replace("""        advertisement[5 + i * 2] = (uint8_t)hex[byte >> 4];
        advertisement[6 + i * 2] = (uint8_t)hex[byte & 15];""",
"""        advertisement[7 + i * 2] = (uint8_t)hex[byte >> 4];
        advertisement[8 + i * 2] = (uint8_t)hex[byte & 15];""")
b.write_text(t,encoding="utf-8")
h=repo/"targets/om6626/src/od_port.h"
u=h.read_text(encoding="utf-8")
u=u.replace("#define OD_FW_PATCH 12","#define OD_FW_PATCH 13")
h.write_text(u,encoding="utf-8")
print("name index fixed")
