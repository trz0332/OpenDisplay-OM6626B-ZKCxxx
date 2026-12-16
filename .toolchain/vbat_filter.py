import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
# 去掉 300mV 偏移
t=t.replace("""    int mv = (int)((uint64_t)code12 * 3600u * 228u / (2048u * 100u)) - 300;
    if (mv < 0) mv = 0;""","""    int mv = (int)((uint64_t)code12 * 3600u * 228u / (2048u * 100u));""")
# 在 cal_tick 里每秒刷新一次电压并做低通
t=t.replace("""void cal_tick(uint32_t now)
{
    if (!cal_wake) return;""","""void cal_tick(uint32_t now)
{
    /* 每秒采样一次电压，4 点低通，抵消逐次开机的 ±0.3V 波动 */
    static uint32_t last;
    if ((uint32_t)(now - last) >= 32768u) {
        last = now;
        int16_t v = 0;
        volatile uint32_t *g = (volatile uint32_t *)0x400A2000u;
        if (drv_adc_read(ADC_CH_GPIO12, &v, 1) == OM_ERROR_OK) {
            uint32_t code = (g[0x20 / 4] & 0xFFFFu) >> 4;
            int mv = (int)((uint64_t)code * 3600u * 228u / (2048u * 100u));
            int filt = (vbat_boot_mv * 3 + mv) / 4;
            vbat_boot_mv = (int16_t)filt;
        }
    }
    if (!cal_wake) return;""")
p.write_text(t,encoding="utf-8")
print("continuous filtered sampling")
