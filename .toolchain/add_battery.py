import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
t=t.replace('#include "evt_timer.h"','#include "evt_timer.h"\n#include "drv_adc.h"')
t=t.replace("static int16_t cal_ppm;","static int16_t cal_ppm;\nstatic int16_t battery_mv = 3000;")
t=t.replace("""static void render(void)
{
    memset(frame, 0x55, OD_PANEL_BYTES);""","""static void battery_init(void)
{
    drv_adc_config_t cfg = {
        .channel = ADC_CH_VBAT,
        .mode = ADC_MODE_SINGLE,
        .gain = ADC_GAIN_1_SEL_VREF_0,
    };
    drv_adc_init(&cfg);
}

static void battery_read(void)
{
    int16_t mv = 0;
    if (drv_adc_read(ADC_CH_VBAT, &mv, 1) == OM_ERROR_OK && mv > 0) battery_mv = mv;
}

static unsigned battery_percent(void)
{
    int mv = battery_mv;
    if (mv <= 2000) return 0;
    if (mv >= 3000) return 100;
    return (unsigned)((mv - 2000) / 10);
}

static void render(void)
{
    memset(frame, 0x55, OD_PANEL_BYTES);""")
t=t.replace("""    /* battery icon + small percentage */
    draw_battery(6, 106, 100);
    draw_ascii(28, 107, 1, "100%");""","""    /* battery icon + percentage */
    battery_read();
    unsigned pct = battery_percent();
    draw_battery(6, 106, pct);
    char batt[5];
    batt[0] = (char)('0' + pct / 100);
    batt[1] = (char)('0' + (pct / 10) % 10);
    batt[2] = (char)('0' + pct % 10);
    batt[3] = '%';
    batt[4] = '\\0';
    if (pct < 100) { batt[0] = batt[1]; batt[1] = batt[2]; batt[2] = '%'; batt[3] = '\\0'; }
    if (pct < 10) { batt[0] = batt[2]; batt[1] = '%'; batt[2] = '\\0'; }
    draw_ascii(28, 107, 1, batt);""")
t=t.replace("    evt_timer_set(&minute_timer, 60000u, EVT_TIMER_REPEAT, on_minute, 0);","    battery_init();\n    evt_timer_set(&minute_timer, 60000u, EVT_TIMER_REPEAT, on_minute, 0);")
p.write_text(t,encoding="utf-8")
print("battery adc wired")
