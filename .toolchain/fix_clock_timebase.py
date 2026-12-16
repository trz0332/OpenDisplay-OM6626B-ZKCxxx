import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
t=t.replace("return base_epoch + (board_now() - base_tick) / 1000u;",
            "return base_epoch + (board_now() - base_tick) / 32768u;   /* PMU timer is 32.768 kHz */")
t=t.replace("next_refresh = now + 60000u;   /* one full refresh per minute */",
            "next_refresh = now + OD_TICKS(60000u);   /* one full refresh per minute */")
p.write_text(t,encoding="utf-8")
print("timebase fixed")
