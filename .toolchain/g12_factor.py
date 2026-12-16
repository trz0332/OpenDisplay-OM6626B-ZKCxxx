import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace('''    /* 直连 VCC 读 GPIO12：1/3 增益、内部 1.2V 基准，满量程 3.6V。
     * 先按理论 3600/2048 换算，实测后再修正系数。 */
    int mv = (int)((uint64_t)code12 * 3600u / 2048u);''',
'''    /* GPIO12 直连 VCC：实测 3.3V 时 code12=825，对应引脚电压 1.45V，
     * 即该输入有约 1/2.28 的内部分压。满量程 3.6V：
     *   mv = code12 * 3600 * 228 / (2048 * 100)   →  825 -> 3300mV */
    int mv = (int)((uint64_t)code12 * 3600u * 228u / (2048u * 100u));''')
p.write_text(t,encoding="utf-8")
print("factor 2.28 applied")
