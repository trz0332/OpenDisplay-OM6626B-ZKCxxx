import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
old='''    /* DAIF PD_CFG0: bit5 INPUT_SELN_VBAT=0, bit21 CALI_EN_VBAT=1 */
    *(volatile uint32_t *)0x400A0000u = (*(volatile uint32_t *)0x400A0000u & ~(1u << 5)) | (1u << 21);'''
new='''    /* DAIF PD_CFG0: bit5 INPUT_SELN_VBAT=0（选 VBAT 输入），
     * bit21 CALI_EN_VBAT 必须为 0：置 1 会把输入切到内部基准，
     * 读到的是固定 ~1.47V，与真实电池电压无关。 */
    *(volatile uint32_t *)0x400A0000u &= ~((1u << 5) | (1u << 21));'''
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
print("CALI_EN_VBAT cleared")
