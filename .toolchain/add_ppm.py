import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
t=t.replace("static volatile bool minute_flag;","static volatile bool minute_flag;\nstatic int16_t cal_ppm;          /* crystal trim, written over BLE CTS as 2 bytes */")
t=t.replace("""static uint32_t now_epoch(void)
{
    if (!time_valid) return 0;
    return base_epoch + (board_now() - base_tick) / 32768u;   /* 32.768 kHz PMU timer */
}""","""static uint32_t now_epoch(void)
{
    if (!time_valid) return 0;
    uint32_t ticks = board_now() - base_tick;
    uint64_t scaled = (uint64_t)ticks * (uint64_t)(1000000 + cal_ppm);
    return base_epoch + (uint32_t)(scaled / 1000000u / 32768u);
}""")
t=t.replace("""void clock_set_time(const uint8_t *data, uint16_t len)
{
    if (len < 10) return;""","""void clock_set_time(const uint8_t *data, uint16_t len)
{
    if (len == 2) {
        /* Calibration: signed ppm, little endian. */
        cal_ppm = (int16_t)((uint16_t)data[0] | ((uint16_t)data[1] << 8));
        return;
    }
    if (len < 10) return;""")
p.write_text(t,encoding="utf-8")
print("ppm calibration added")
