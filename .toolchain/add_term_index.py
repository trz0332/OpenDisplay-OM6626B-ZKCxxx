import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/calendar.c")
t=p.read_text(encoding="utf-8")
t=t.replace("""const char *cal_term_name(int y, int m, int d)
{
    if (y < 2000 || y > 2099) return 0;
    for (int i = 0; i < 24; ++i) {
        if (1 + i / 2 == m && term_day[y - 2000][i] == d) return term_names[i];
    }
    return 0;
}""","""int cal_term_index(int y, int m, int d)
{
    if (y < 2000 || y > 2099) return -1;
    for (int i = 0; i < 24; ++i) {
        if (1 + i / 2 == m && term_day[y - 2000][i] == d) return i;
    }
    return -1;
}

const char *cal_term_name(int y, int m, int d)
{
    int i = cal_term_index(y, m, d);
    return i < 0 ? 0 : term_names[i];
}""")
p.write_text(t,encoding="utf-8")
h=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/calendar.h")
s=h.read_text(encoding="utf-8")
s=s.replace("const char *cal_term_name(int y, int m, int d);","const char *cal_term_name(int y, int m, int d);\n\n/* Index 0..23 of the solar term on that date, or -1. */\nint cal_term_index(int y, int m, int d);")
h.write_text(s,encoding="utf-8")
print("calendar index added")
