import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
c=repo/"targets/om6626/src/cal_page.c"
t=c.read_text(encoding="utf-8")
t=t.replace("""    /* 单通道序列的数据落在 CH_0；满量程 3.3V 对应 32768 */
    vbat_boot_mv = (int16_t)((uint32_t)vbat_boot_ch0 * 3300u / 32768u);""",
"""    /* 数据可能落在 CH_0 或 CH_1：取非零的那个；满量程 3.3V 对应 32768 */
    {
        uint32_t raw = vbat_boot_ch1 ? vbat_boot_ch1 : vbat_boot_ch0;
        int mv = (int)((uint64_t)raw * 3300u / 32768u);
        vbat_boot_mv = (int16_t)(mv > 0 ? mv : v);
    }""")
# remove GPIO2 experiment (keeps ADC configured for VBAT)
s=t.find("    /* 对照实验：同一 ADC 读悬空的 GPIO2")
if s!=-1:
    e=t.find("}", t.find("if (drv_adc_read(ADC_CH_GPIO2", s))+1
    t=t[:s]+t[e+1:]
c.write_text(t,encoding="utf-8")

m=repo/"targets/om6626/src/main.c"
u=m.read_text(encoding="utf-8")
start=u.index("static bool load_address(uint8_t address[6])")
end=u.index("int main(void)")
new='''static bool load_address(uint8_t address[6])
{
    if (nvds_init(PORT_NVDS_OFFSET) == NVDS_OK) {
        nvds_tag_len_t len = 6;
        if (nvds_get(NVDS_TAG_BD_ADDRESS, &len, address) == NVDS_OK &&
            len == 6 && (address[5] & 0xc0u) == 0xc0u) return true;
    }
    /* 每台设备独立的随机静态地址（原版逻辑），首次生成后存入 NVDS */
    uint32_t first = drv_rng_get();
    uint32_t second = drv_rng_get();
    memcpy(address, &first, 4);
    address[4] = (uint8_t)second;
    address[5] = (uint8_t)((second >> 8) & 0x3fu) | 0xc0u;
    nvds_put(NVDS_TAG_BD_ADDRESS, 6, address);
    return true;
}

'''
u=u[:start]+new+u[end:]
m.write_text(u,encoding="utf-8")
print("address random per device, VBAT robust")
