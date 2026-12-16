/* ZKC21B clock application (Chinese UI): time/date/week, lunar date and solar
 * terms on a 122x250 four-colour panel, with BLE Current Time Service sync. */
#include <string.h>

#include "od_port.h"
#include "clock.h"
#include "board.h"
#include "boot_font.h"
#include "calendar.h"
#include "cjk_font.h"
#include "evt_timer.h"

enum {
    INK_BLACK = 0, INK_WHITE = 1, INK_YELLOW = 2, INK_RED = 3,
};

static uint8_t frame[OD_PANEL_BYTES];
static uint32_t base_epoch;      /* seconds since 1970-01-01 UTC */
static uint32_t base_tick;       /* board_now() (32.768 kHz ticks) at set time */
static bool time_valid;
static bool force_refresh = true;
static bool refreshing;
static uint32_t next_refresh;
static evt_timer_t minute_timer;
static volatile bool minute_flag;
static int16_t cal_ppm;

static void fill(unsigned x, unsigned y, unsigned width, unsigned height, uint8_t ink)
{
    for (unsigned ly = y; ly < y + height; ++ly) {
        for (unsigned lx = x; lx < x + width; ++lx) {
            unsigned pixel = (OD_HEIGHT - 1u - lx) * OD_STRIDE + ly;
            unsigned shift = 6u - (pixel % 4u) * 2u;
            frame[pixel / 4u] = (uint8_t)((frame[pixel / 4u] & ~(3u << shift)) | (ink << shift));
        }
    }
}

static void draw_ascii(unsigned x, unsigned y, unsigned scale, const char *text)
{
    for (; *text; ++text, x += 6 * scale) {
        const char *glyph = strchr(boot_font_chars, *text);
        if (!glyph) continue;
        const uint8_t *columns = boot_font[glyph - boot_font_chars];
        for (unsigned col = 0; col < 5; ++col) {
            for (unsigned row = 0; row < 7; ++row) {
                if (columns[col] & (1u << row))
                    fill(x + col * scale, y + row * scale, scale, scale, INK_BLACK);
            }
        }
    }
}

static const uint8_t *cjk_lookup(uint32_t cp)
{
    int lo = 0, hi = CJK_GLYPHS - 1;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;
        if (cjk_cp[mid] == cp) return cjk_bitmap[mid];
        if (cjk_cp[mid] < cp) lo = mid + 1; else hi = mid - 1;
    }
    return 0;
}

static void draw_cjk_char(uint32_t cp, unsigned x, unsigned y)
{
    const uint8_t *glyph = cjk_lookup(cp);
    if (!glyph) { fill(x, y, 16, 16, INK_BLACK); return; }
    for (unsigned row = 0; row < 16; ++row) {
        uint16_t bits = (uint16_t)((glyph[row * 2] << 8) | glyph[row * 2 + 1]);
        for (unsigned col = 0; col < 16; ++col) {
            if (bits & (0x8000u >> col)) fill(x + col, y + row, 1, 1, INK_BLACK);
        }
    }
}

/* UTF-8 string -> 16x16 glyphs; returns the x position after the text. */
static unsigned draw_cjk_text(unsigned x, unsigned y, const char *text)
{
    while (*text) {
        unsigned char c0 = (unsigned char)text[0];
        uint32_t cp;
        if (c0 < 0x80) { ++text; continue; }
        if ((c0 & 0xf0u) == 0xe0u) {
            cp = ((uint32_t)(c0 & 0x0fu) << 12) |
                 ((uint32_t)((unsigned char)text[1] & 0x3fu) << 6) |
                 ((uint32_t)((unsigned char)text[2] & 0x3fu));
            text += 3;
        } else {
            ++text;
            continue;
        }
        draw_cjk_char(cp, x, y);
        x += 16;
    }
    return x;
}

static void draw_day_cn(unsigned day, unsigned x, unsigned y)
{
    static const uint32_t num[11] = {
        0, 0x4E00, 0x4E8C, 0x4E09, 0x56DB, 0x4E94, 0x516D, 0x4E03, 0x516B, 0x4E5D, 0x5341,
    };
    if (day <= 10) {
        draw_cjk_char(0x521D, x, y);            /* 初 */
        draw_cjk_char(num[day], x + 16, y);
    } else if (day < 20) {
        draw_cjk_char(0x5341, x, y);            /* 十 */
        draw_cjk_char(num[day - 10], x + 16, y);
    } else if (day == 20) {
        draw_cjk_char(0x4E8C, x, y);            /* 二 */
        draw_cjk_char(0x5341, x + 16, y);
    } else if (day < 30) {
        draw_cjk_char(0x5EFF, x, y);            /* 廿 */
        draw_cjk_char(num[day - 20], x + 16, y);
    } else {
        draw_cjk_char(0x4E09, x, y);            /* 三 */
        draw_cjk_char(0x5341, x + 16, y);
    }
}

/* Howard Hinnant's days_from_civil, epoch 1970-01-01. */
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
    const int yy = (int)yoe + era * 400;
    const unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const unsigned mp = (5 * doy + 2) / 153;
    *d = doy - (153 * mp + 2) / 5 + 1;
    *m = mp + (mp < 10 ? 3 : -9);
    *y = yy + (*m <= 2);
}

static uint32_t now_epoch(void)
{
    if (!time_valid) return 0;
    uint32_t ticks = board_now() - base_tick;
    uint64_t scaled = (uint64_t)ticks * (uint64_t)(1000000 + cal_ppm);
    return base_epoch + (uint32_t)(scaled / 1000000u / 32768u);
}

static const char *const term_cn[24] = {
    "小寒", "大寒", "立春", "雨水", "惊蛰", "春分", "清明", "谷雨",
    "立夏", "小满", "芒种", "夏至", "小暑", "大暑", "立秋", "处暑",
    "白露", "秋分", "寒露", "霜降", "立冬", "小雪", "大雪", "冬至",
};

static void draw_battery(unsigned x, unsigned y, unsigned pct)
{
    fill(x, y, 16, 8, INK_BLACK);
    fill(x + 1, y + 1, 14, 6, INK_WHITE);
    fill(x + 16, y + 2, 2, 4, INK_BLACK);
    unsigned w = (14u * pct) / 100u;
    if (w) fill(x + 1, y + 1, w, 6, INK_BLACK);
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
        line[5] = '\0';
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
    line[10] = '\0';
    draw_ascii(6, 66, 2, line);

    static const uint32_t week_cp[7] = {
        0x65E5, 0x4E00, 0x4E8C, 0x4E09, 0x56DB, 0x4E94, 0x516D,
    };
    unsigned wd = (unsigned)((days % 7 + 7 + 4) % 7);
    unsigned x = OD_HEIGHT - 6 - 32;   /* right-aligned weekday */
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
    if (term >= 0) draw_cjk_text(OD_HEIGHT - 6 - 32, y, term_cn[term]);   /* right-aligned */

    /* battery icon + percentage */
    unsigned pct = 100;   /* ADC 采样暂时停用，先保证稳定 */
    draw_battery(6, 106, pct);
    char batt[5];
    batt[0] = (char)('0' + pct / 100);
    batt[1] = (char)('0' + (pct / 10) % 10);
    batt[2] = (char)('0' + pct % 10);
    batt[3] = '%';
    batt[4] = '\0';
    if (pct < 100) { batt[0] = batt[1]; batt[1] = batt[2]; batt[2] = '%'; batt[3] = '\0'; }
    if (pct < 10) { batt[0] = batt[2]; batt[1] = '%'; batt[2] = '\0'; }
    draw_ascii(28, 107, 1, batt);

    refreshing = true;
    od_panel_start(frame, board_now());
}
static void on_minute(evt_timer_t *timer, void *param)
{
    (void)timer;
    (void)param;
    minute_flag = true;
}

void clock_init(void)
{
    time_valid = false;
    force_refresh = true;
    next_refresh = board_now();
    evt_timer_set(&minute_timer, 60000u, EVT_TIMER_REPEAT, on_minute, 0);
}

void clock_set_time(const uint8_t *data, uint16_t len)
{
    if (len == 2) {
        /* Calibration: signed ppm, little endian. */
        cal_ppm = (int16_t)((uint16_t)data[0] | ((uint16_t)data[1] << 8));
        return;
    }
    if (len < 10) return;
    unsigned year = (unsigned)data[0] | ((unsigned)data[1] << 8);
    unsigned month = data[2], day = data[3];
    unsigned hour = data[4], minute = data[5], second = data[6];
    if (month < 1 || month > 12 || day < 1 || day > 31 || hour > 23 || minute > 59 || second > 59)
        return;
    int32_t days = days_from_civil((int)year, month, day);
    base_epoch = (uint32_t)days * 86400u + hour * 3600u + minute * 60u + second;
    base_tick = board_now();
    time_valid = true;
    force_refresh = true;
}

void od_session_reset(void)
{
}

void od_refresh_complete(bool success)
{
    (void)success;
    refreshing = false;
}

void clock_poll(uint32_t now)
{
    /* A full 4-colour refresh blocks long enough to drop the BLE link, so never
     * start one while a central is connected - unless the host just set the
     * time, in which case the write already completed and a redraw matters more. */
    if (od_ble_connected() && !force_refresh) return;
    if (od_panel_busy()) return;
    if (refreshing) refreshing = false;
    if (force_refresh || minute_flag || (int32_t)(now - next_refresh) >= 0) {
        force_refresh = false;
        minute_flag = false;
        next_refresh = now + OD_TICKS(60000u);
        render();
    }
}
