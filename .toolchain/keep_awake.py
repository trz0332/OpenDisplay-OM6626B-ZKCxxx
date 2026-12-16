import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
t=t.replace("""        bool pending = od_ble_poll(now);
        if (!pending && !od_panel_busy()) {
            OM_CRITICAL_BEGIN();
            if (evt_get_all() == 0) pm_power_manage();
            OM_CRITICAL_END();
        }""","""        od_ble_poll(now);
        /* Stay awake so the device remains discoverable for the web app;
         * windowed advertising + retention can be added later. */""")
p.write_text(t,encoding="utf-8")
print("pm sleep disabled for discoverability")
