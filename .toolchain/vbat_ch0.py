import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("volatile uint32_t vbat_boot_cfg0, vbat_boot_cfg2, vbat_boot_ch1, vbat_boot_daif;",
            "volatile uint32_t vbat_boot_cfg0, vbat_boot_cfg2, vbat_boot_ch1, vbat_boot_ch0, vbat_boot_daif;")
t=t.replace("    vbat_boot_ch1  = g[0x24 / 4];","    vbat_boot_ch0  = g[0x20 / 4];   /* 单通道序列：数据落在 CH_0 */\n    vbat_boot_ch1  = g[0x24 / 4];")
p.write_text(t,encoding="utf-8")
print("capture CH0")
