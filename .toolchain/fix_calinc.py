import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/protocol.c")
t=p.read_text(encoding="utf-8")
if '#include "cal_page.h"' not in t:
    first=t.index("#include")
    t=t[:first]+'#include "cal_page.h"\n'+t[first:]
p.write_text(t,encoding="utf-8")
print("include added")
