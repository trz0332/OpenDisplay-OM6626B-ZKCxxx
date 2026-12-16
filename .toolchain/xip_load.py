import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/protocol.c")
t=p.read_text(encoding="utf-8")
t=t.replace("""    uint8_t hdr[8];
    drv_sf_read(OM_SF, 0, IMG_FLASH_ADDR, hdr, sizeof(hdr));""","""    uint8_t hdr[8];
    memcpy(hdr, (const void *)IMG_FLASH_ADDR, sizeof(hdr));   /* 直接 XIP 读 */""")
t=t.replace("    drv_sf_read(OM_SF, 0, IMG_FLASH_ADDR + sizeof(hdr), image, len);","    memcpy(image, (const void *)(IMG_FLASH_ADDR + sizeof(hdr)), len);")
p.write_text(t,encoding="utf-8")
print("load via XIP")
