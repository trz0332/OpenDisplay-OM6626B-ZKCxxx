import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("""    uint32_t raw16 = n ? (acc / (uint32_t)n) : 0;
    uint32_t code12 = raw16 >> 4;
    int mv = (int)((uint64_t)code12 * 3000u * 1043u / (2048u * 1000u));""",
"""    uint32_t raw16 = n ? (acc / (uint32_t)n) : 0;
    uint32_t code12 = raw16 >> 4;
    /* 实测：TTL 3.3V 供电时 code12 = 838。
     * 说明 VBAT 引脚前面有约 1/2.69 的分压，满量程 3000mV 对应 code 2048：
     *   mv = code12 * 3000 * 269 / (2048 * 100)   →  838 -> 3301mV */
    int mv = (int)((uint64_t)code12 * 3000u * 269u / (2048u * 100u));""")
p.write_text(t,encoding="utf-8")
print("divider 2.69 applied")
