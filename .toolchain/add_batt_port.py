import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/cal_page.c"
t=p.read_text(encoding="utf-8")
t=t.replace('#include "boot_font.h"','#include "boot_font.h"\n#include "drv_adc.h"')
if "battery_mv_now" not in t:
    t=t.replace("uint32_t cal_epoch(uint32_t now)",'''static bool adc_ready;
static int16_t batt_mv;

uint16_t cal_battery_mv(void)
{
    if (!adc_ready) {
        drv_adc_config_t cfg = {
            .channel = ADC_CH_VBAT,
            .mode = ADC_MODE_SINGLE,
            .gain = ADC_GAIN_1_SEL_VREF_0,
        };
        drv_adc_init(&cfg);
        adc_ready = true;
    }
    int16_t mv = 0;
    if (drv_adc_read(ADC_CH_VBAT, &mv, 1) == OM_ERROR_OK && mv > 0) batt_mv = mv;
    return (uint16_t)(batt_mv > 0 ? batt_mv : 0);
}

uint32_t cal_epoch(uint32_t now)''')
# display voltage instead of BATT
t=t.replace('draw_ascii(175, 108, 1, "BATT");','''{
        uint16_t mv = cal_battery_mv();
        char vb[8];
        vb[0] = (char)('0' + mv / 1000 % 10);
        vb[1] = '.';
        vb[2] = (char)('0' + mv / 100 % 10);
        vb[3] = (char)('0' + mv / 10 % 10);
        vb[4] = 'V';
        vb[5] = 0;
        draw_ascii(175, 108, 1, vb);
    }''')
p.write_text(t,encoding="utf-8")

h=repo/"targets/om6626/src/cal_page.h"
s=h.read_text(encoding="utf-8")
s=s.replace("uint32_t cal_epoch(uint32_t now);","uint32_t cal_epoch(uint32_t now);\nuint16_t cal_battery_mv(void);")
h.write_text(s,encoding="utf-8")

b=repo/"targets/om6626/src/ble.c"
u=b.read_text(encoding="utf-8")
u=u.replace('#include "board.h"','#include "board.h"\n#include "cal_page.h"')
u=u.replace('''    return (struct MsdAdvertisement){
        .company_id = OD_COMPANY_ID,
        .status = reboot_flag ? OD_MSD_STATUS_REBOOT_FLAG : 0,
    };''','''    uint16_t mv = cal_battery_mv();
    uint16_t raw = (uint16_t)(mv / 10u);
    return (struct MsdAdvertisement){
        .company_id = OD_COMPANY_ID,
        .battery_voltage_low = (uint8_t)(raw & 0xffu),
        .status = (uint8_t)((reboot_flag ? OD_MSD_STATUS_REBOOT_FLAG : 0) | ((raw >> 8) & 1u)),
    };''')
b.write_text(u,encoding="utf-8")

bp=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/build_win.py")
bt=bp.read_text(encoding="utf-8")
if '"hal/driver/om6626"' not in bt:
    bt=bt.replace('"hal/driver/include", "hal/device/include",','"hal/driver/include", "hal/driver/om6626", "hal/device/include",')
bp.write_text(bt,encoding="utf-8")
print("battery wired")
