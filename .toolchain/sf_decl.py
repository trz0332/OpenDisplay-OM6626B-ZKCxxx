import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/protocol.c")
t=p.read_text(encoding="utf-8")
t=t.replace('#include "drv_sf.h"','#include "om_driver.h"\n\n/* serial-flash API (declared locally: SDK header needs extra config types) */\nextern void drv_sf_read_fast(OM_SF_Type *sf, uint32_t cs, uint32_t addr, void *data, uint32_t length);\nextern void drv_sf_write(OM_SF_Type *sf, uint32_t cs, uint32_t addr, const void *data, uint32_t length);\nextern void drv_sf_erase(OM_SF_Type *sf, uint32_t cs, uint32_t addr, uint32_t length);')
p.write_text(t,encoding="utf-8")
print("local sf decls")
