import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
start=t.index("static void render(void)")
end=t.index("\n}\n\nstatic void on_minute", start)+3
new='''static void draw_battery(unsigned x, unsigned y, unsigned pct)
{
    fill(x, y, 26, 12, INK_BLACK);
    fill(x + 2, y + 2, 22, 8, INK_WHITE);
    fill(x + 26, y + 3, 3, 6, INK_BLACK);
    unsigned w = (22u * pct) / 100u;
    if (w) fill(x + 2, y + 2, w, 8, INK_BLACK);
}

static void render(void)
{
    memset(frame, 0x55, OD_PANEL_BYTES);

    uint32_t epoch = now_epoch();
    int32_t days = (int32_t)(epoch / 86400u);
    uint32_t rem = epoch % 86400u;
    unsigned hour = rem / 3600u, minute = (rem / 60u) % 60u;
    int year;
    unsigned month, day;
    civil_from_days(days, &year, &month, &day);

    char line[12];
    if (time_valid) {
        line[0] = (char)('0' + hour / 10);
        line[1] = (char)('0' + hour % 10);
        line[2] = ':';
        line[3] = (char)('0' + minute / 10);
        line[4] = (char)('0' + minute % 10);
        line[5] = '\\0';
    } else {
        strcpy(line, "--:--");
    }
    draw_ascii(6, 4, 8, line);

    /* date + weekday on one line: 2026-12-07 周一 */
    line[0] = (char)('0' + year / 1000 % 10);
    line[1] = (char)('0' + year / 100 % 10);
    line[2] = (char)('0' + year / 10 % 10);
    line[3] = (char)('0' + year % 10);
    line[4] = '-';
    line[5] = (char)('0' + month / 10);
    line[6] = (char)('0' + month % 10);
    line[7] = '-';
    line[8] = (char)('0' + day / 10);
    line[9] = (char)('0' + day % 10);
    line[10] = '\\0';
    draw_ascii(6, 66, 2, line);

    static const uint32_t week_cp[7] = {
        0x65E5, 0x4E00, 0x4E8C, 0x4E09, 0x56DB, 0x4E94, 0x516D,
    };
    unsigned wd = (unsigned)((days % 7 + 7 + 4) % 7);
    unsigned x = 6 + 10 * 12 + 10;
    x = draw_cjk_text(x, 64, "周");
    draw_cjk_char(week_cp[wd], x, 64);

    /* lunar + solar term on one line */
    x = 6;
    unsigned y = 84;
    int ly, lmonth, lday, lleap;
    if (cal_lunar(year, (int)month, (int)day, &ly, &lmonth, &lday, &lleap)) {
        x = draw_cjk_text(x, y, "农历");
        if (lleap) x = draw_cjk_text(x, y, "闰");
        static const uint32_t mon_cp[13] = {
            0, 0x6B63, 0x4E8C, 0x4E09, 0x56DB, 0x4E94, 0x516D, 0x4E03, 0x516B, 0x4E5D, 0x5341, 0x51AC, 0x814A,
        };
        draw_cjk_char(mon_cp[lmonth], x, y);
        x += 16;
        x = draw_cjk_text(x, y, "月");
        draw_day_cn((unsigned)lday, x, y);
        /* advance past the two day glyphs */
        x += (lday <= 10 || (lday >= 20 && lday <= 30)) ? 32 : 32;
        x += 8;
    }
    int term = cal_term_index(year, (int)month, (int)day);
    if (term >= 0) draw_cjk_text(x, y, term_cn[term]);

    /* battery icon + small percentage */
    draw_battery(6, 104, 100);
    draw_ascii(40, 107, 1, "100%");

    refreshing = true;
    od_panel_start(frame, board_now());
}'''
t=t[:start]+new+t[end:]
p.write_text(t,encoding="utf-8")
print("render replaced")
