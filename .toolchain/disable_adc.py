import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
# 暂时停用 ADC 采样，先保证系统稳定（ADC 稍后单独调试）
t=t.replace("    battery_read();\n    unsigned pct = battery_percent();","    unsigned pct = 100;   /* ADC 采样暂时停用，先保证稳定 */")
p.write_text(t,encoding="utf-8")
print("adc call disabled")
