/* Calendar page for the ZKC21B port firmware: month grid + lunar + week number.
 * Rendering coordinates are screen coordinates (x 0..249, y 0..121); the panel
 * buffer uses the same row/col mapping as boot.c. */
#include <string.h>

#include "od_port.h"
#include "cal_page.h"
#include "calendar.h"
#include "cjk_cal.h"
#include "boot_font.h"
#include "evt_timer.h"
#include "drv_adc.h"
#include "drv_pinmux.h"

enum { INK_BLACK = 0, INK_WHITE = 1, INK_YELLOW = 2, INK_RED = 3 };

static uint8_t frame[OD_PANEL_BYTES];
static uint8_t mode;
static bool time_valid;
static uint32_t base_epoch, base_tick;
static int32_t last_day = -1;

static void fill(unsigned x, unsigned y, unsigned w, unsigned h, uint8_t ink)
{
    for (unsigned yy = y; yy < y + h; ++yy)
        for (unsigned xx = x; xx < x + w; ++xx) {
            unsigned pixel = (OD_HEIGHT - 1u - xx) * OD_STRIDE + yy;
            unsigned shift = 6u - (pixel % 4u) * 2u;
            frame[pixel / 4u] = (uint8_t)((frame[pixel / 4u] & ~(3u << shift)) | (ink << shift));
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


extern volatile int16_t vbat_boot_mv;

uint16_t cal_battery_mv(void)
{
    return (uint16_t)(vbat_boot_mv > 0 ? vbat_boot_mv : 0);
}

uint32_t cal_epoch(uint32_t now)
{
    if (!time_valid) return 0;
    return base_epoch + (now - base_tick) / 32768u;
}

bool cal_has_time(void) { return time_valid; }

volatile int16_t vbat_boot_mv;
volatile int vbat_boot_err;
volatile uint32_t vbat_boot_cfg0, vbat_boot_cfg2, vbat_boot_ch1, vbat_boot_ch0, vbat_boot_daif;
volatile int16_t gpio2_raw;

void cal_vbat_probe_boot(void)
{
    drv_adc_config_t cfg = {
        .channel = ADC_CH_VBAT,
        .mode = ADC_MODE_SINGLE,
        .gain = ADC_GAIN_1_3,
        .sampling_cycles = ADC_SAMPLING_CYCLES_128,
        .sum_num = ADC_SUM_NUM_256,
    };
    drv_adc_init(&cfg);
    /* DAIF PD_CFG0: bit5 INPUT_SELN_VBAT=0, bit21 CALI_EN_VBAT=1 */
    *(volatile uint32_t *)0x400A0000u = (*(volatile uint32_t *)0x400A0000u & ~(1u << 5)) | (1u << 21);
    int16_t v = 0;
    uint32_t best = 0;
    volatile uint32_t *g = (volatile uint32_t *)0x400A2000u;
    /* 连采 4 次取最大值：首次转换常是残留/未建立的值 */
    for (int i = 0; i < 4; ++i) {
        vbat_boot_err = (int)drv_adc_read(ADC_CH_VBAT, &v, 1);
        uint32_t r = g[0x20 / 4];
        if (r > best) best = r;
        for (volatile int d = 0; d < 20000; ++d) { }
    }
    vbat_boot_mv = (int16_t)v;
    vbat_boot_cfg0 = g[0x0C / 4];
    vbat_boot_cfg2 = g[0x14 / 4];
    vbat_boot_ch0  = g[0x20 / 4];   /* 单通道序列：数据落在 CH_0 */
    vbat_boot_ch1  = g[0x24 / 4];
    vbat_boot_daif = *(volatile uint32_t *)0x400A0000u;
    /* 数据可能落在 CH_0 或 CH_1：取非零的那个；满量程 3.3V 对应 32768 */
    {
        uint32_t raw = best ? best : (vbat_boot_ch1 ? vbat_boot_ch1 : vbat_boot_ch0);
        int mv = (int)((uint64_t)raw * 3300u / 32768u);
        vbat_boot_mv = (int16_t)(mv > 0 ? mv : v);
    }
}

static evt_timer_t cal_timer;
static bool cal_wake;

static void cal_timer_cb(evt_timer_t *timer, void *param)
{
    (void)timer;
    (void)param;
    cal_wake = true;
}

static void cal_arm(uint32_t now)
{
    if (!time_valid) return;
    uint32_t sod = cal_epoch(now) % 86400u;
    uint32_t left = (sod < 60u) ? 86400u : (86400u - sod);   /* seconds to next midnight */
    uint32_t step = left > 3600u ? 3600u : left;             /* hourly chunks: timer max ~18h */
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

    uint32_t rem = epoch % 86400u;
    unsigned hour = rem / 3600u, minute = (rem / 60u) % 60u;
    (void)hour; (void)minute;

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

    /* right column: vertical divider + horizontal separators */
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

    {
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
