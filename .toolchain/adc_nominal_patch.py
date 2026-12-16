import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/.deps/freeink/sdk/hal/driver/om6626/drv_adc.c")
t=p.read_text(encoding="utf-8")
old="""                k = adc_env.ft_calib_ex_value.gain_error_vbat / 32768.0f;
                ret = (int16_t)(ret_raw * 3 * 1000 * k / 2048.0f + 0.5);"""
new="""                k = adc_env.ft_calib_ex_value.gain_error_vbat / 32768.0f;
                if (k <= 0.0f) k = 1.04286f;   /* no CPFT calib: nominal scale */
                ret = (int16_t)(ret_raw * 3 * 1000 * k / 2048.0f + 0.5);"""
if old not in t:
    raise SystemExit("pattern not found")
t=t.replace(old,new,1)
p.write_text(t,encoding="utf-8")
print("nominal fallback added")
