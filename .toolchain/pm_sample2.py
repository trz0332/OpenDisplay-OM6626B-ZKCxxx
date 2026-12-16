import subprocess, time, sys
elf = r"D:\Seafile\OM6626B\OpenDisplay-OM6626B\targets\om6626\build\board21\i2c1-pm\opendisplay-zkc21b-nae4.elf"
names = ["pm_sleep_ticks", "pm_last_dt", "pm_max_dt", "od_loops", "od_pm_wakes", "od_deep_sleeps", "od_adv_running"]

def read(tries=3):
    for _ in range(tries):
        out = subprocess.run([sys.executable, r"D:\Seafile\OM6626B\.toolchain\swd_read.py",
                              "globals", "--elf", elf] + names,
                             capture_output=True, text=True)
        vals = {}
        for line in out.stdout.splitlines():
            if "=" not in line:
                continue
            key = line.split()[0]
            try:
                vals[key] = int(line.split("=")[1].split("(")[0].strip())
            except Exception:
                pass
        if len(vals) >= 6:
            return vals
        time.sleep(1)
    return None

prev = None
t0 = time.time()
while time.time() - t0 < 420:
    v = read()
    el = int(time.time() - t0)
    if v is None:
        print(f"[{el:3d}s] 读不到（可能在深睡，SWD 不应答）", flush=True)
    else:
        d = ""
        if prev:
            dt_ticks = v["pm_sleep_ticks"] - prev["pm_sleep_ticks"]
            dt_loops = v["od_loops"] - prev["od_loops"]
            d = f" Δtick={dt_ticks:8d} Δloop={dt_loops:7d}"
        print(f"[{el:3d}s] loops={v['od_loops']:8d} deep={v['od_deep_sleeps']:7d} "
              f"sleepT={v['pm_sleep_ticks']:9d} last_dt={v['pm_last_dt']:5d} max_dt={v['pm_max_dt']:5d} "
              f"adv={v['od_adv_running']}{d}", flush=True)
        prev = v
    time.sleep(20)
