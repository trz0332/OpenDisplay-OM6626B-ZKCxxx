import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
# replace boot probe body tail: compute mv from CH0 raw and store
t=t.replace("""    vbat_boot_daif = *(volatile uint32_t *)0x400A0000u;""","""    vbat_boot_daif = *(volatile uint32_t *)0x400A0000u;
    /* 单通道序列的数据落在 CH_0；满量程 3.3V 对应 32768 */
    vbat_boot_mv = (int16_t)((uint32_t)vbat_boot_ch0 * 3300u / 32768u);""")
p.write_text(t,encoding="utf-8")
print("mv computed from CH0")
