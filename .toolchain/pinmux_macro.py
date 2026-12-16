import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("    drv_pin_mux_set(2, (pin_func_t)PINMUX_PAD2_INPUT_MODE_CFG);","    DRV_PIN_MUX_SET(2, PINMUX_PAD2_INPUT_MODE_CFG);")
p.write_text(t,encoding="utf-8")
print("macro form")
