import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")

# proper ISO week
start=t.index("static int iso_week(int32_t days)")
end=t.index("uint32_t cal_epoch(uint32_t now)")
new='''static int iso_week(int32_t days)
{
    /* day 0 = 1970-01-01 (Thursday). Monday-based weekday: 0=Mon. */
    int wd = (int)(((days + 3) % 7 + 7) % 7);
    int32_t thursday = days + (3 - wd);          /* Thursday of this ISO week */
    int y; unsigned m, d;
    civil_from_days(thursday, &y, &m, &d);
    int32_t jan1 = days_from_civil(y, 1, 1);
    return (int)((thursday - jan1) / 7) + 1;
}

'''
t=t[:start]+new+t[end:]

# grid: move up, tighter pitch so row 6 is not clipped
t=t.replace("unsigned x = 4 + col * 23, y = 19 + row * 16;","unsigned x = 4 + col * 23, y = 17 + row * 15;")
t=t.replace("draw_ascii(x + 6, y + 4, 1, p);","draw_ascii(x + 6, y + 3, 1, p);")
t=t.replace("draw_ascii_white(x + 6, y + 4, 1, p);","draw_ascii_white(x + 6, y + 3, 1, p);")
p.write_text(t,encoding="utf-8")
print("week + grid fixed")
