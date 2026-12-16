import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")
t=t.replace('    draw_ascii(171, 108, 1, "BATT");','''    {
        int mv = vbat_boot_mv;
        if (mv <= 0) mv = 0;
        char vb[8];
        vb[0] = (char)('0' + (mv / 1000) % 10);
        vb[1] = '.';
        vb[2] = (char)('0' + (mv / 100) % 10);
        vb[3] = (char)('0' + (mv / 10) % 10);
        vb[4] = 'V';
        vb[5] = 0;
        draw_ascii(173, 108, 1, vb);
    }''')
p.write_text(t,encoding="utf-8")
print("voltage shown on calendar")
