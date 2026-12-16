import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
old="""        if (!pending && !od_panel_busy()) {
            OM_CRITICAL_BEGIN();
            if (evt_get_all() == 0) pm_power_manage();
            OM_CRITICAL_END();
        }"""
new="""        (void)pending;
        /* 方案A：关闭睡眠，保证 BLE 常驻广播（HA / 网页随时可连） */"""
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
print("sleep disabled (plan A)")
