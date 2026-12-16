import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/protocol.c")
t=p.read_text(encoding="utf-8")
t=t.replace("extern void drv_sf_read_fast(OM_SF_Type *sf, uint32_t cs, uint32_t addr, void *data, uint32_t length);","extern void drv_sf_read(OM_SF_Type *sf, uint32_t cs, uint32_t addr, void *data, uint32_t length);")
t=t.replace("drv_sf_read_fast(OM_SF, 0,","drv_sf_read(OM_SF, 0,")
p.write_text(t,encoding="utf-8")
print("use drv_sf_read")
