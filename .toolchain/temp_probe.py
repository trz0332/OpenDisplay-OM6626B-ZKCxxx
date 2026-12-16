import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace('#include "boot_font.h"','#include "boot_font.h"\n#include "drv_adc.h"')
if "cal_temp_probe" not in t:
    t=t.replace("uint32_t cal_epoch(uint32_t now)",'''static int16_t adc_temp;
static int adc_err = -1;

/* 仅测试内部温度通道，验证 ADC 通路是否可用（不读 VBAT）。 */
static void cal_temp_probe(void)
{
    static bool ready;
    if (!ready) {
        drv_adc_config_t cfg = {
            .channel = ADC_CH_TEMPERATURE,
            .mode = ADC_MODE_SINGLE,
            .gain = ADC_GAIN_1_3,
        };
        drv_adc_init(&cfg);
        ready = true;
    }
    int16_t v = 0;
    adc_err = (int)drv_adc_read(ADC_CH_TEMPERATURE, &v, 1);
    if (adc_err == 0) adc_temp = v;
}

uint32_t cal_epoch(uint32_t now)''')
    t=t.replace('    draw_ascii(175, 108, 1, "BATT");','''    cal_temp_probe();
    {
        char tb[14];
        int n = 0;
        tb[n++] = 'T';
        int tv = adc_temp;
        if (tv < 0) { tb[n++] = '-'; tv = -tv; }
        tb[n++] = (char)('0' + (tv / 100) % 10);
        tb[n++] = (char)('0' + (tv / 10) % 10);
        tb[n++] = (char)('0' + tv % 10);
        tb[n++] = ' ';
        tb[n++] = 'E';
        tb[n++] = (char)('0' + adc_err % 10);
        tb[n] = 0;
        draw_ascii(171, 110, 1, tb);
    }''')
p.write_text(t,encoding="utf-8")
print("temp probe added")
