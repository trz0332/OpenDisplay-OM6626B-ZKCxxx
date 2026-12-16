import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
old='''static bool load_address(uint8_t address[6])
{
    if (nvds_init(PORT_NVDS_OFFSET) != NVDS_OK) return false;
    /* 强制固定身份：设备名恒为 ODC7F607，HA / 网页都能稳定识别 */
    static const uint8_t fixed_addr[6] = {0x07, 0xf6, 0xc7, 0x41, 0xf2, 0xc4};
    memcpy(address, fixed_addr, 6);
    nvds_del(NVDS_TAG_BD_ADDRESS);
    nvds_put(NVDS_TAG_BD_ADDRESS, 6, address);
    return true;
}'''
new='''static bool load_address(uint8_t address[6])
{
    /* 固定身份；NVDS 坏了也不阻塞启动（否则 BLE 起不来，整机像“死机”） */
    static const uint8_t fixed_addr[6] = {0x07, 0xf6, 0xc7, 0x41, 0xf2, 0xc4};
    memcpy(address, fixed_addr, 6);
    if (nvds_init(PORT_NVDS_OFFSET) == NVDS_OK) nvds_put(NVDS_TAG_BD_ADDRESS, 6, address);
    return true;
}'''
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
print("load_address never blocks boot")
