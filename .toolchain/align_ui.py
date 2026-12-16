import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
t=t.replace("""static void draw_battery(unsigned x, unsigned y, unsigned pct)
{
    fill(x, y, 26, 12, INK_BLACK);
    fill(x + 2, y + 2, 22, 8, INK_WHITE);
    fill(x + 26, y + 3, 3, 6, INK_BLACK);
    unsigned w = (22u * pct) / 100u;
    if (w) fill(x + 2, y + 2, w, 8, INK_BLACK);
}""","""static void draw_battery(unsigned x, unsigned y, unsigned pct)
{
    fill(x, y, 16, 8, INK_BLACK);
    fill(x + 1, y + 1, 14, 6, INK_WHITE);
    fill(x + 16, y + 2, 2, 4, INK_BLACK);
    unsigned w = (14u * pct) / 100u;
    if (w) fill(x + 1, y + 1, w, 6, INK_BLACK);
}""")
t=t.replace("    unsigned x = 6 + 10 * 12 + 10;","    unsigned x = OD_HEIGHT - 6 - 32;   /* right-aligned weekday */")
t=t.replace("    if (term >= 0) draw_cjk_text(x, y, term_cn[term]);","    if (term >= 0) draw_cjk_text(OD_HEIGHT - 6 - 32, y, term_cn[term]);   /* right-aligned */")
t=t.replace("""    draw_battery(6, 104, 100);
    draw_ascii(40, 107, 1, "100%");""","""    draw_battery(6, 106, 100);
    draw_ascii(28, 107, 1, "100%");""")
p.write_text(t,encoding="utf-8")
print("aligned right, smaller battery")
