import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
t=t.replace("""    /* A full 4-colour refresh blocks long enough to drop the BLE link, so never
     * start one while a central is connected. */
    if (od_ble_connected()) return;""","""    /* A full 4-colour refresh blocks long enough to drop the BLE link, so never
     * start one while a central is connected - unless the host just set the
     * time, in which case the write already completed and a redraw matters more. */
    if (od_ble_connected() && !force_refresh) return;""")
p.write_text(t,encoding="utf-8")
print("allow forced refresh while connected")
