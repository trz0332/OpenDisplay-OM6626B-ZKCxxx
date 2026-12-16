import subprocess, time, sys
elf = r"D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\board21\i2c1-pm\opendisplay-zkc21b-nae4.elf"
names = ["pm_sleep_ticks", "pm_last_dt", "pm_max_dt", "od_loops", "od_pm_wakes", "od_deep_sleeps", "od_adv_running"]

def read():
    out = subprocess.run([sys.executable, r"D:\Seafile\OM6626B\.toolchain\swd_read.py",
                          "globals", "--elf", elf] + names,
                         capture_output=True, text=True)
    vals = {}
    for line in out.stdout.splitlines():
        parts = line.split("=")
        if len(parts) == 2:
            key = parts[0].split()[0]
            vals[key] = int(parts[1].split("(")[0].strip())
    return vals

def show(tag, v, prev=None):
    extra = ""
    if prev:
        d = {k: v.get(k, 0) - prev.get(k, 0) for k in ("pm_sleep_ticks", "od_loops", "pm_max_dt")}
        extra = f"  Δticks={d['pm_sleep_ticks']:8d} Δloops={d['od_loops']:8d} maxdt={v.get('pm_max_dt')}"
    print(f"{tag:>10}: loops={v.get('od_loops'):8d} wakes={v.get('od_pm_wakes'):8d} deep={v.get('od_deep_sleeps'):6d} "
          f"sleep_ticks={v.get('pm_sleep_ticks'):9d} last_dt={v.get('pm_last_dt'):5d} adv={v.get('od_adv_running')}{extra}")
    sys.stdout.flush()

v0 = read(); show("t=0", v0)
time.sleep(30)
v1 = read(); show("t=30s", v1, v0)
time.sleep(120)
v2 = read(); show("t=150s", v2, v1)
time.sleep(120)
v3 = read(); show("t=270s", v3, v2)
