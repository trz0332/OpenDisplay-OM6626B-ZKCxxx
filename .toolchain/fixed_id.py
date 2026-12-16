import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
old='''    /* Random static BLE identity, stable after reboot and unique per tag. */
    uint32_t first = drv_rng_get();
    uint32_t second = drv_rng_get();
    memcpy(address, &first, 4);
    address[4] = (uint8_t)second;
    address[5] = (uint8_t)((second >> 8) & 0x3fu) | 0xc0u;
    return nvds_put(NVDS_TAG_BD_ADDRESS, 6, address) == NVDS_OK;'''
new='''    /* 固定身份（原厂地址 C4:F2:41:C7:F6:07 的小端），保证设备名恒定 ODC7F607 */
    static const uint8_t fixed_addr[6] = {0x07, 0xf6, 0xc7, 0x41, 0xf2, 0xc4};
    memcpy(address, fixed_addr, 6);
    nvds_put(NVDS_TAG_BD_ADDRESS, 6, address);
    return true;'''
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
print("fixed identity restored")
