import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace('#include "evt_timer.h"','#include "evt_timer.h"\n#include "drv_adc.h"')
if "cal_vbat_probe" not in t:
    t=t.replace("static evt_timer_t cal_timer;",'''static int16_t vbat_mv;
static int vbat_err = -1;

static void cal_vbat_probe(void)
{
    static bool ready;
    if (!ready) {
        drv_adc_config_t cfg = {
            .channel = ADC_CH_VBAT,
            .mode = ADC_MODE_SINGLE,
            .gain = ADC_GAIN_1_SEL_VREF_0,
            .sampling_cycles = ADC_SAMPLING_CYCLES_128,
            .sum_num = ADC_SUM_NUM_256,
        };
        drv_adc_init(&cfg);
        ready = true;
    }
    int16_t v = 0;
    vbat_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);
    if (vbat_err == 0) vbat_mv = v;
}

static evt_timer_t cal_timer;''')
    t=t.replace('    draw_ascii(171, 108, 1, "BATT");','''    {
        static bool probed;
        if (!probed) { cal_vbat_probe(); probed = true; }
        char vb[10];
        int mv = vbat_mv < 0 ? -vbat_mv : vbat_mv;
        vb[0] = 'V';
        vb[1] = (char)('0' + (mv / 1000) % 10);
        vb[2] = (char)('0' + (mv / 100) % 10);
        vb[3] = (char)('0' + (mv / 10) % 10);
        vb[4] = (char)('0' + mv % 10);
        vb[5] = ' ';
        vb[6] = 'E';
        vb[7] = (char)('0' + (vbat_err < 0 ? 9 : vbat_err % 10));
        vb[8] = 0;
        draw_ascii(171, 108, 1, vb);
    }''')
p.write_text(t,encoding="utf-8")
print("long-sampling VBAT probe")
