/* SPDX-License-Identifier: GPL-3.0-only */
/* ZKC21B-NE4 的日历页排版（由 cal_page.c 调用，只负责画）。 */
#include <string.h>

#include "od_port.h"
#include "cal_page.h"
#include "cal_layout.h"
#include "calendar.h"
#include "cjk_cal.h"
#include "boot_font.h"

enum { INK_BLACK = CAL_INK_BLACK, INK_WHITE = CAL_INK_WHITE, INK_YELLOW = CAL_INK_YELLOW, INK_RED = CAL_INK_RED };

/* 2.13" 的版面坐标是 250x122 横版（fill() 再做旋转映射到 122x250 的面板 RAM） */
enum { PAGE_W = 250, PAGE_H = 122 };

static uint8_t frame[OD_PANEL_BYTES];

static void fill(unsigned x, unsigned y, unsigned w, unsigned h, uint8_t ink)
{
    for (unsigned yy = y; yy < y + h; ++yy) {
        if (yy >= PAGE_H) continue;                  /* clip: keeps glyphs from
                                                      * spilling into other rows */
        for (unsigned xx = x; xx < x + w; ++xx) {
            if (xx >= PAGE_W) continue;
            unsigned pixel = (OD_HEIGHT - 1u - xx) * OD_STRIDE + yy;
            unsigned shift = 6u - (pixel % 4u) * 2u;
            frame[pixel / 4u] = (uint8_t)((frame[pixel / 4u] & ~(3u << shift)) | (ink << shift));
        }
    }
}

static void draw_ascii(unsigned x, unsigned y, unsigned scale, const char *s)
{
    for (; *s; ++s, x += 6 * scale) {
        const char *g = strchr(boot_font_chars, *s);
        if (!g) continue;
        const uint8_t *cols = boot_font[g - boot_font_chars];
        for (unsigned c = 0; c < 5; ++c)
            for (unsigned r = 0; r < 7; ++r)
                if (cols[c] & (1u << r)) fill(x + c * scale, y + r * scale, scale, scale, INK_BLACK);
    }
}

static void draw_ascii_white(unsigned x, unsigned y, unsigned scale, const char *s)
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

/* 3.29V, or --.--V before the first valid sample. */
static void draw_voltage(unsigned x, unsigned y, uint16_t mv)
{
    char vb[7];
    if (mv == 0) {
        vb[0] = '-'; vb[1] = '-'; vb[2] = '.'; vb[3] = '-'; vb[4] = '-'; vb[5] = 'V'; vb[6] = 0;
    } else {
        vb[0] = (char)('0' + (mv / 1000) % 10);
        vb[1] = '.';
        vb[2] = (char)('0' + (mv / 100) % 10);
        vb[3] = (char)('0' + (mv / 10) % 10);
        vb[4] = 'V';
        vb[5] = 0;
    }
    draw_ascii(x, y, 1, vb);
}

static const uint8_t *cjk_lookup(uint32_t cp)
{
    for (int i = 0; i < CJK_CAL_N; ++i) if (cjk_cal_cp[i] == cp) return cjk_cal_bitmap[i];
    return 0;
}

static void draw_cjk(uint32_t cp, unsigned x, unsigned y)
{
    const uint8_t *g = cjk_lookup(cp);
    if (!g) return;
    for (unsigned r = 0; r < 16; ++r) {
        uint16_t bits = (uint16_t)((g[r * 2] << 8) | g[r * 2 + 1]);
        for (unsigned c = 0; c < 16; ++c)
            if (bits & (0x8000u >> c)) fill(x + c, y + r, 1, 1, INK_BLACK);
    }
}


void cal_layout_draw(const struct cal_view *view, uint32_t now)
{
    memset(frame, 0x55, OD_PANEL_BYTES);

    const int year = view->year;
    const unsigned month = view->month;
    const unsigned mday = view->mday;
    const int32_t days = view->days;

    /* weekday headers: 日 一 二 三 四 五 六 */
    static const uint32_t wd[7] = {0x65E5, 0x4E00, 0x4E8C, 0x4E09, 0x56DB, 0x4E94, 0x516D};
    for (unsigned i = 0; i < 7; ++i) {
        unsigned x = 4 + i * 23;
        if (i == 0 || i == 6) fill(x, 1, 20, 17, INK_RED);
        const uint8_t *g = cjk_lookup(wd[i]);
        if (g) {
            for (unsigned r = 0; r < 16; ++r) {
                uint16_t bits = (uint16_t)((g[r * 2] << 8) | g[r * 2 + 1]);
                for (unsigned c = 0; c < 16; ++c)
                    if (bits & (0x8000u >> c))
                        fill(x + 2 + c, 1 + r, 1, 1, (i == 0 || i == 6) ? INK_WHITE : INK_BLACK);
            }
        }
    }

    /* month grid: 6 rows x 7 cols, cells 23x16 starting at y=18 */
    int32_t first = days - (int32_t)mday + 1;
    int32_t first_wd = (first % 7 + 7 + 4) % 7;      /* 1970-01-01 = Thursday(4) */
    int32_t mdays = (int32_t)view->month_days;
    for (int32_t d = 1; d <= mdays; ++d) {
        int32_t cell = first_wd + d - 1;
        unsigned col = (unsigned)(cell % 7), row = (unsigned)(cell / 7);
        unsigned x = 4 + col * 23, y = 17 + row * 15;
        char num[3] = {(char)('0' + d / 10), (char)('0' + d % 10), 0};
        char *p = num;
        if (d < 10) p = &num[1];
        if (d == (int32_t)mday) {
            fill(x, y, 21, 15, INK_RED);
            draw_ascii_white(x + 6, y + 3, 1, p);
        } else {
            draw_ascii(x + 6, y + 3, 1, p);
        }
    }

    /* right column: vertical divider + 4 separators => 5 bands
     * (year / date / lunar / week / battery voltage). */
    for (unsigned yy = 0; yy < PAGE_H; ++yy) fill(171, yy, 1, 1, INK_BLACK);
    static const unsigned lines[] = {27, 53, 79, 103};
    for (unsigned i = 0; i < 4; ++i) fill(172, lines[i], 74, 1, INK_BLACK);

    /* Column geometry: x 172..249 (78 px wide), bands 0-26 / 28-52 / 54-78 / 80-102 / 104-121. */
    enum { COL_X = 172, COL_W = 78 };
    char buf[12];

    /* band 1: 2026年 —— scale 2 digits (4*12=48) + 16 px glyph = 64 px, centred */
    buf[0] = (char)('0' + year / 1000 % 10);
    buf[1] = (char)('0' + year / 100 % 10);
    buf[2] = (char)('0' + year / 10 % 10);
    buf[3] = (char)('0' + year % 10);
    buf[4] = 0;
    {
        unsigned x = COL_X + (COL_W - 64u) / 2u;      /* 7 */
        draw_ascii(x, 6, 2, buf);
        draw_cjk(0x5E74, x + 4 * 12 + 1, 4);          /* 年 */
    }

    /* band 2: 12月8日 —— no leading zeros; width depends on the digit count,
     * so centre by the computed width. */
    {
        char md[3], dd[3];
        unsigned mn = month >= 10 ? 2u : 1u;
        unsigned dn = mday >= 10 ? 2u : 1u;
        if (mn == 2) { md[0] = (char)('0' + month / 10); md[1] = (char)('0' + month % 10); }
        else md[0] = (char)('0' + month % 10);
        md[mn] = 0;
        if (dn == 2) { dd[0] = (char)('0' + mday / 10); dd[1] = (char)('0' + mday % 10); }
        else dd[0] = (char)('0' + mday % 10);
        dd[dn] = 0;
        unsigned width = mn * 6u + 16u + dn * 6u + 16u;
        unsigned x = COL_X + (COL_W - width) / 2u;
        draw_ascii(x, 36, 1, md);
        draw_cjk(0x6708, x + mn * 6u, 32);                    /* 月 */
        draw_ascii(x + mn * 6u + 16u, 36, 1, dd);
        draw_cjk(0x65E5, x + mn * 6u + 16u + dn * 6u, 32);    /* 日 */
    }

    /* band 3: lunar, e.g. 十月三十 —— 4~5 glyphs, centred when it fits */
    int ly, lm, ld, leap;
    if (cal_lunar(year, (int)month, (int)mday, &ly, &lm, &ld, &leap)) {
        static const uint32_t mon_cp[13] = {0, 0x6B63,0x4E8C,0x4E09,0x56DB,0x4E94,0x516D,0x4E03,0x516B,0x4E5D,0x5341,0x51AC,0x814A};
        static const uint32_t dig[11] = {0,0x4E00,0x4E8C,0x4E09,0x56DB,0x4E94,0x516D,0x4E03,0x516B,0x4E5D,0x5341};
        uint32_t cps[6];
        unsigned n = 0;
        if (leap) cps[n++] = 0x95F0;                  /* 闰 */
        cps[n++] = mon_cp[lm];
        cps[n++] = 0x6708;                            /* 月 */
        if (ld <= 10) { cps[n++] = 0x521D; cps[n++] = dig[ld]; }        /* 初X */
        else if (ld < 20) { cps[n++] = 0x5341; cps[n++] = dig[ld - 10]; } /* 十X */
        else if (ld == 20) { cps[n++] = 0x4E8C; cps[n++] = 0x5341; }    /* 二十 */
        else if (ld < 30) { cps[n++] = 0x5EFF; cps[n++] = dig[ld - 20]; } /* 廿X */
        else { cps[n++] = 0x4E09; cps[n++] = 0x5341; }                  /* 三十 */
        unsigned width = n * 16u;
        unsigned x = width < COL_W ? COL_X + (COL_W - width) / 2u : COL_X;
        /* A leap month makes five glyphs (闰 + 月 + 月 + 2 digits) = 80 px, which
         * is 2 px wider than the column: tighten the pitch there instead of
         * clipping the last glyph at the panel edge. */
        unsigned step = n >= 5 ? 15u : 16u;
        for (unsigned i = 0; i < n; ++i, x += step) draw_cjk(cps[i], x, 58);
    }

    /* band 4: 49周 —— 1~2 digits at scale 2 (12 px each) + 16 px glyph, centred */
    /* ISO 周号是 1..53；原来 %53 会把第 53 周变成 0 再被抬成 1，显示成“01周”。 */
    int week = view->week;
    if (week < 1) week = 1;
    {
        char wk[3];
        unsigned n = week >= 10 ? 2u : 1u;
        if (n == 2) { wk[0] = (char)('0' + week / 10); wk[1] = (char)('0' + week % 10); }
        else wk[0] = (char)('0' + week % 10);
        wk[n] = 0;
        unsigned x = COL_X + (COL_W - (n * 12u + 16u)) / 2u;
        draw_ascii(x, 84, 2, wk);
        draw_cjk(0x5468, x + n * 12u, 82);            /* 周 */
    }

    /* band 5: battery voltage (mV -> "3.29V") */
    {
        unsigned vw = view->battery_mv ? 30u : 36u;
        draw_voltage(COL_X + (COL_W - vw) / 2u, 108, view->battery_mv);
    }

    od_panel_start(frame, now);
}



void cal_layout_ruler(uint32_t now)
{
    memset(frame, 0x55, OD_PANEL_BYTES);
    /* border */
    fill(0, 0, 250, 1, INK_BLACK);
    fill(0, 121, 250, 1, INK_BLACK);
    fill(0, 0, 1, 122, INK_BLACK);
    fill(249, 0, 1, 122, INK_BLACK);
    /* horizontal rulers every 10 px with y labels */
    for (unsigned y = 0; y <= 121; y += 10) {
        fill(10, y, 240, 1, INK_BLACK);
        char b[4];
        b[0] = (char)('0' + (y / 100) % 10);
        b[1] = (char)('0' + (y / 10) % 10);
        b[2] = (char)('0' + y % 10);
        b[3] = 0;
        draw_ascii(2, y + 1 < 120 ? y + 1 : 118, 1, b);
    }
    /* vertical markers every 25 px */
    for (unsigned x = 0; x <= 249; x += 25) fill(x, 0, 1, 122, INK_BLACK);
    od_panel_start(frame, now);
}
