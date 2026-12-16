import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("""uint16_t cal_battery_mv(void)
{
    /* ADC 读取暂时禁用：驱动缺 CPFT 校准，读 VBAT 会让系统异常 */
    return 0;
}""","""uint16_t cal_battery_mv(void)
{
    return (uint16_t)(vbat_boot_mv > 0 ? vbat_boot_mv : 0);
}""")
p.write_text(t,encoding="utf-8")
print("MSD uses VBAT value")
