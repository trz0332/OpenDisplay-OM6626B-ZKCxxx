import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/ble.c")
t=p.read_text(encoding="utf-8")
t=t.replace(".prim_intv_min = 3200, .prim_intv_max = 3200,   /* 3200 x 0.625ms = 2 s */",
            ".prim_intv_min = 800, .prim_intv_max = 800,     /* 800 x 0.625ms = 0.5 s */")
p.write_text(t,encoding="utf-8")
print("adv back to 0.5s")
