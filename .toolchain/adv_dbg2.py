import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/ble.c")
t=p.read_text(encoding="utf-8")
t=t.replace("{ om_error_t _e = ob_gap_adv_start(0, &adv_params, &adv_data, &scan_data);","{ int _e = (int)ob_gap_adv_start(0, &adv_params, &adv_data, &scan_data);")
p.write_text(t,encoding="utf-8")
print("fixed type")
