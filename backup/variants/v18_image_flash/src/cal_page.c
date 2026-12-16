/* Calendar page for the ZKC21B port firmware: month grid + lunar + week number.
 * Rendering coordinates are screen coordinates (x 0..249, y 0..121); the panel
 * buffer uses the same row/col mapping as boot.c.
 *
 * The battery/VCC readout was removed on request: the ADC data on this board
 * never produced a trustworthy absolute voltage, so the page no longer samples
 * it and the right column no longer has a voltage line. */
#include <string.h>

#include "od_port.h"
#include "cal_page.h"
#include "calendar.h"
#include "cjk_cal.h"
#include "boot_font.h"
#include "evt_timer.h"

enum { INK_BLACK = 0, INK_WHITE = 1, INK_YELLOW = 2, INK_RED = 3 };

/* Visible page, in drawing coordinates (the panel is mounted rotated). */
enum { PAGE_W = 250, PAGE_H = 122 };

static uint8_t frame[OD_PANEL_BYTES];
static uint8_t mode;
static bool time_valid;
static uint32_t base_epoch, base_tick;
static int32_t last_day = -1;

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

static int32_t days_from_civil(int y, unsigned m, unsigned d)
{
    y -= m <= 2;
    const int era = (y >= 0 ? y : y - 399) / 400;
    const unsigned yoe = (unsigned)(y - era * 400);
    const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + (int)doe - 719468;
}

static void civil_from_days(int32_t z, int *y, unsigned *m, unsigned *d)
{
    z += 719468;
    const int era = (z >= 0 ? z : z - 146096) / 146097;
    const unsigned doe = (unsigned)(z - era * 146097);
    const unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    const unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const unsigned mp = (5 * doy + 2) / 153;
    *d = doy - (153 * mp + 2) / 5 + 1;
    *m = mp + (mp < 10 ? 3 : -9);
    *y = (int)yoe + era * 400 + (*m <= 2);
}

static int iso_week(int32_t days)
{
    /* day 0 = 1970-01-01 (Thursday). Monday-based weekday: 0=Mon. */
    int wd = (int)(((days + 3) % 7 + 7) % 7);
    int32_t thursday = days + (3 - wd);          /* Thursday of this ISO week */
    int y; unsigned m, d;
    civil_from_days(thursday, &y, &m, &d);
    int32_t jan1 = days_from_civil(y, 1, 1);
    return (int)((thursday - jan1) / 7) + 1;
}

uint32_t cal_epoch(uint32_t now)
{
    if (!time_valid) return 0;
    return base_epoch + (now - base_tick) / 32768u;
}

bool cal_has_time(void) { return time_valid; }

static evt_timer_t cal_timer;
static bool cal_wake;

static void cal_timer_cb(evt_timer_t *timer, void *param)
{
    (void)timer;
    (void)param;
    cal_wake = true;
}

/* 一次定时最长能睡多久：PMU 定时器 32 位 @32768 Hz，evt_timer 的上限是
 * 2^31-1 tick（约 18.2 小时），这里留余量用 17 小时。
 * 原来固定按 1 小时分段，导致每天要醒 24 次；改成 17 小时一段后
 * 每天只需 1~2 次，而且最后一步仍然精确落在零点。 */
#define CAL_MAX_STEP_S   61200u

static void cal_arm(uint32_t now)
{
    if (!time_valid) return;
    uint32_t sod = cal_epoch(now) % 86400u;
    uint32_t left = (sod < 60u) ? 86400u : (86400u - sod);   /* seconds to next midnight */
    uint32_t step = left > CAL_MAX_STEP_S ? CAL_MAX_STEP_S : left;
    evt_timer_set(&cal_timer, step * 1000u, EVT_TIMER_ONE_SHOT, cal_timer_cb, 0);
}

void cal_set_time(const uint8_t *d, uint32_t now)
{
    unsigned year = (unsigned)d[0] | ((unsigned)d[1] << 8);
    unsigned month = d[2], day = d[3], hh = d[4], mm = d[5], ss = d[6];
    if (month < 1 || month > 12 || day < 1 || day > 31 || hh > 23 || mm > 59 || ss > 59) return;
    base_epoch = (uint32_t)days_from_civil((int)year, month, day) * 86400u + hh * 3600u + mm * 60u + ss;
    base_tick = now;
    time_valid = true;
    last_day = -1;
    cal_arm(now);
}

void cal_render(uint32_t now)
{
    memset(frame, 0x55, OD_PANEL_BYTES);

    uint32_t epoch = cal_epoch(now);
    int32_t days = (int32_t)(epoch / 86400u);
    int year;
    unsigned month, mday;
    civil_from_days(days, &year, &month, &mday);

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
    int32_t mdays = days_from_civil(year + (month == 12), month == 12 ? 1 : month + 1, 1) - first;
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

    /* right column: vertical divider + 3 separators => 4 equal bands
     * (year / date / lunar / week). The old 5th band used to hold the
     * battery voltage and is gone, so the four rows now use the full height. */
    for (unsigned yy = 0; yy < PAGE_H; ++yy) fill(171, yy, 1, 1, INK_BLACK);
    static const unsigned lines[] = {30, 61, 91};
    for (unsigned i = 0; i < 3; ++i) fill(172, lines[i], 74, 1, INK_BLACK);

    /* Column geometry: x 172..249 (78 px wide), bands 0-29 / 30-60 / 61-90 / 91-121. */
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
        draw_ascii(x, 9, 2, buf);
        draw_cjk(0x5E74, x + 4 * 12 + 1, 7);          /* 年 */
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
        draw_ascii(x, 41, 1, md);
        draw_cjk(0x6708, x + mn * 6u, 37);                    /* 月 */
        draw_ascii(x + mn * 6u + 16u, 41, 1, dd);
        draw_cjk(0x65E5, x + mn * 6u + 16u + dn * 6u, 37);    /* 日 */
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
        for (unsigned i = 0; i < n; ++i, x += step) draw_cjk(cps[i], x, 68);
    }

    /* band 4: 49周 —— 1~2 digits at scale 2 (12 px each) + 16 px glyph, centred */
    /* ISO 周号是 1..53；原来 %53 会把第 53 周变成 0 再被抬成 1，显示成“01周”。 */
    int week = iso_week(days);
    if (week < 1) week = 1;
    {
        char wk[3];
        unsigned n = week >= 10 ? 2u : 1u;
        if (n == 2) { wk[0] = (char)('0' + week / 10); wk[1] = (char)('0' + week % 10); }
        else wk[0] = (char)('0' + week % 10);
        wk[n] = 0;
        unsigned x = COL_X + (COL_W - (n * 12u + 16u)) / 2u;
        draw_ascii(x, 100, 2, wk);
        draw_cjk(0x5468, x + n * 12u, 98);            /* 周 */
    }

    last_day = days;
    od_panel_start(frame, now);
}


static void cal_render_ruler(uint32_t now)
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

void cal_set_mode(uint8_t m, uint32_t now)
{
    mode = m;
    if (mode == 1) { cal_render(now); cal_arm(now); }
    else if (mode == 0) { extern void od_show_saved_image(uint32_t); od_show_saved_image(now); }
    else if (mode == 2) cal_render_ruler(now);
}

bool cal_is_calendar(void) { return mode == 1; }

void cal_tick(uint32_t now)
{
    if (!cal_wake) return;
    cal_wake = false;
    if (mode != 1 || !time_valid) return;
    if (od_panel_busy()) { cal_arm(now); return; }
    int32_t day = (int32_t)(cal_epoch(now) / 86400u);
    if (day != last_day) cal_render(now);
    cal_arm(now);          /* next wake: still to midnight, or +24h after it */
}
