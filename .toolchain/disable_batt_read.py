import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
start=t.index("uint16_t cal_battery_mv(void)")
end=t.index("uint32_t cal_epoch(uint32_t now)")
safe='''uint16_t cal_battery_mv(void)
{
    /* ADC 读取暂时禁用：驱动缺 CPFT 校准，读 VBAT 会让系统异常 */
    return 0;
}

'''
t=t[:start]+safe+t[end:]
p.write_text(t,encoding="utf-8")
print("battery read disabled")
