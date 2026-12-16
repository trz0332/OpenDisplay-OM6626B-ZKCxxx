import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
start=t.index("static bool load_address(uint8_t address[6])")
end=t.index("int main(void)")
new='''static bool load_address(uint8_t address[6])
{
    if (nvds_init(PORT_NVDS_OFFSET) != NVDS_OK) return false;
    /* 强制固定身份：设备名恒为 ODC7F607，HA / 网页都能稳定识别 */
    static const uint8_t fixed_addr[6] = {0x07, 0xf6, 0xc7, 0x41, 0xf2, 0xc4};
    memcpy(address, fixed_addr, 6);
    nvds_del(NVDS_TAG_BD_ADDRESS);
    nvds_put(NVDS_TAG_BD_ADDRESS, 6, address);
    return true;
}

'''
t=t[:start]+new+t[end:]
p.write_text(t,encoding="utf-8")
print("forced fixed identity")
