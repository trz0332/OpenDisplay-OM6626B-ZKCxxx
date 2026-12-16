import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
old='''    int16_t mv = 0;
    if (drv_adc_read(ADC_CH_VBAT, &mv, 1) == OM_ERROR_OK && mv > 0) batt_mv = mv;
    return (uint16_t)(batt_mv > 0 ? batt_mv : 0);'''
new='''    int16_t mv = 0;
    int16_t tmp = 0;
    int err_v = (int)drv_adc_read(ADC_CH_VBAT, &mv, 1);
    int err_t = (int)drv_adc_read(ADC_CH_TEMPERATURE, &tmp, 1);
    batt_err = err_v;
    batt_temp = (err_t == 0) ? tmp : err_t;
    if (err_v == 0 && mv > 0) batt_mv = mv;
    return (uint16_t)(batt_mv > 0 ? batt_mv : 0);'''
assert old in t
t=t.replace(old,new)
t=t.replace("static bool adc_ready;","static bool adc_ready;\nstatic int batt_err;\nstatic int16_t batt_temp;")
# debug line instead of voltage
old_disp='''{
        uint16_t mv = cal_battery_mv();
        char vb[8];
        vb[0] = (char)('0' + mv / 1000 % 10);
        vb[1] = '.';
        vb[2] = (char)('0' + mv / 100 % 10);
        vb[3] = (char)('0' + mv / 10 % 10);
        vb[4] = 'V';
        vb[5] = 0;
        draw_ascii(175, 108, 1, vb);
    }'''
new_disp='''{
        uint16_t mv = cal_battery_mv();
        char vb[16];
        int n = 0;
        vb[n++] = 'E'; vb[n++] = (char)('0' + batt_err % 10); vb[n++] = ' ';
        vb[n++] = (char)('0' + mv / 1000 % 10);
        vb[n++] = (char)('0' + mv / 100 % 10);
        vb[n++] = (char)('0' + mv / 10 % 10);
        vb[n++] = 'M'; vb[n++] = 'V'; vb[n++] = ' ';
        vb[n++] = (char)('0' + (batt_temp / 10) % 10); vb[n++] = (char)('0' + (batt_temp % 10));
        vb[n] = 0;
        draw_ascii(173, 110, 1, vb);
    }'''
assert old_disp in t
t=t.replace(old_disp,new_disp)
p.write_text(t,encoding="utf-8")
print("debug line added")
