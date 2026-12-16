import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cal_page.c")
t=p.read_text(encoding="utf-8")

# white text helper
t=t.replace("static const uint8_t *cjk_lookup(uint32_t cp)",
'''static void draw_ascii_white(unsigned x, unsigned y, unsigned scale, const char *s)
{
    for (; *s; ++s, x += 6 * scale) {
        const char *g = strchr(boot_font_chars, *s);
        if (!g) continue;
        const uint8_t *cols = boot_font[g - boot_font_chars];
        for (unsigned c = 0; c < 5; ++c)
            for (unsigned r = 0; r < 7; ++r)
                if (cols[c] & (1u << r)) fill(x + c * scale, y + r * scale, scale, scale, INK_WHITE);
    }
}

static const uint8_t *cjk_lookup(uint32_t cp)''')

# today cell: real digits in white
old_today='''        if (d == (int32_t)mday) {
            fill(x, y, 21, 15, INK_RED);
            fill(x + 3, y + 4, 5, 7, INK_WHITE);
            fill(x + 11, y + 4, 5, 7, INK_WHITE);
        } else {
            draw_ascii(x + 6, y + 4, 1, p);
        }'''
new_today='''        if (d == (int32_t)mday) {
            fill(x, y, 21, 15, INK_RED);
            draw_ascii_white(x + 6, y + 4, 1, p);
        } else {
            draw_ascii(x + 6, y + 4, 1, p);
        }'''
assert old_today in t
t=t.replace(old_today,new_today,1)

# right column: separators + spaced rows
start=t.index("    /* right column */")
end=t.index("    last_day = days;", start)
new_right='''    /* right column: vertical divider + horizontal separators */
    for (unsigned yy = 0; yy < OD_HEIGHT; ++yy) fill(171, yy, 1, 1, INK_BLACK);
    static const unsigned lines[] = {27, 53, 79, 103};
    for (unsigned i = 0; i < 4; ++i) fill(172, lines[i], 74, 1, INK_BLACK);

    char buf[12];
    buf[0] = (char)('0' + year / 1000 % 10);
    buf[1] = (char)('0' + year / 100 % 10);
    buf[2] = (char)('0' + year / 10 % 10);
    buf[3] = (char)('0' + year % 10);
    buf[4] = 0;
    draw_ascii(175, 4, 2, buf);
    draw_cjk(0x5E74, 175 + 4 * 12 + 1, 2);          /* 年 */

    /* 12月8日 */
    buf[0] = (char)('0' + month / 10);
    buf[1] = (char)('0' + month % 10);
    buf[2] = 0;
    draw_ascii(175, 32, 1, buf);
    draw_cjk(0x6708, 175 + 12, 28);                 /* 月 */
    buf[0] = (char)('0' + (mday / 10) % 10);
    buf[1] = (char)('0' + mday % 10);
    buf[2] = 0;
    draw_ascii(175 + 28, 32, 1, buf);
    draw_cjk(0x65E5, 175 + 40, 28);                 /* 日 */

    /* lunar: 十月三十 */
    int ly, lm, ld, leap;
    if (cal_lunar(year, (int)month, (int)mday, &ly, &lm, &ld, &leap)) {
        static const uint32_t mon_cp[13] = {0, 0x6B63,0x4E8C,0x4E09,0x56DB,0x4E94,0x516D,0x4E03,0x516B,0x4E5D,0x5341,0x51AC,0x814A};
        static const uint32_t dig[11] = {0,0x4E00,0x4E8C,0x4E09,0x56DB,0x4E94,0x516D,0x4E03,0x516B,0x4E5D,0x5341};
        unsigned x = 175;
        if (leap) { draw_cjk(0x95F0, x, 54); x += 16; }
        draw_cjk(mon_cp[lm], x, 54); x += 16;
        draw_cjk(0x6708, x, 54); x += 16;
        if (ld <= 10) { draw_cjk(0x521D, x, 54); draw_cjk(dig[ld], x + 16, 54); }
        else if (ld < 20) { draw_cjk(0x5341, x, 54); draw_cjk(dig[ld - 10], x + 16, 54); }
        else if (ld == 20) { draw_cjk(0x4E8C, x, 54); draw_cjk(0x5341, x + 16, 54); }
        else if (ld < 30) { draw_cjk(0x5EFF, x, 54); draw_cjk(dig[ld - 20], x + 16, 54); }
        else { draw_cjk(0x4E09, x, 54); draw_cjk(0x5341, x + 16, 54); }
    }

    int week = iso_week(days) % 53;
    if (week < 1) week = 1;
    buf[0] = (char)('0' + week / 10);
    buf[1] = (char)('0' + week % 10);
    buf[2] = 0;
    draw_ascii(175, 84, 2, buf);
    draw_cjk(0x5468, 175 + 24, 80);                 /* 周 */

    draw_ascii(175, 108, 1, "BATT");

'''
t=t[:start]+new_right+t[end:]
p.write_text(t,encoding="utf-8")
print("calendar layout updated")
