import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/ble.c")
t=p.read_text(encoding="utf-8")
if "od_adv_err" not in t:
    t=t.replace("static uint32_t advertise_next;","volatile uint8_t od_adv_err = 0xEE;\nvolatile uint8_t od_adv_tries = 0;\nstatic uint32_t advertise_next;")
    t=t.replace("        if (ob_gap_adv_start(0, &adv_params, &adv_data, &scan_data) == OB_ERROR_NO_ERR) {",
"        { om_error_t _e = ob_gap_adv_start(0, &adv_params, &adv_data, &scan_data);\n          od_adv_err = (uint8_t)_e; od_adv_tries++;\n          if (_e == OB_ERROR_NO_ERR) {")
    t=t.replace("""            advertise_pending = false;
        } else {
            advertise_next = now + OD_TICKS(250u);
        }""","""            advertise_pending = false;
        } else {
            advertise_next = now + OD_TICKS(250u);
        } }""")
p.write_text(t,encoding="utf-8")
print("adv debug vars added")
