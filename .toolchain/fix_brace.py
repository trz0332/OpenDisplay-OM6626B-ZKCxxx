import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace("""        vbat_boot_mv = (int16_t)(mv > 0 ? mv : v);
    }


static evt_timer_t cal_timer;""","""        vbat_boot_mv = (int16_t)(mv > 0 ? mv : v);
    }
}

static evt_timer_t cal_timer;""")
p.write_text(t,encoding="utf-8")
print("brace fixed")
