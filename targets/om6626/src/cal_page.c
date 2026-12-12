/* SPDX-License-Identifier: GPL-3.0-only */
/* 日历页的“数据层”：对时、日期推进、农历换算、零点定时。两块板共用。
 *
 * 排版在 cal_21.c / cal_42.c（每块板一份），通过 struct cal_view 交接。
 * 第二页模式（mode 1）每天零点自动重绘；mode 2 是调试刻度页。
 */
#include <string.h>

#include "od_port.h"
#include "cal_page.h"
#include "cal_layout.h"
#include "calendar.h"
#include "cjk_cal.h"
#include "boot_font.h"
#include "evt_timer.h"

static uint8_t mode;
static bool time_valid;
static uint32_t base_epoch, base_tick;
static int32_t last_day = -1;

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

static int iso_week(int32_t days)
{
    int y;
    unsigned m, d;
    civil_from_days(days, &y, &m, &d);
    int32_t jan1 = days_from_civil(y, 1, 1);
    int w = (int)((days - jan1) / 7) + 1;
    if (w < 1) w = 1;
    if (w > 53) w = 53;
    return w;
}

uint32_t cal_epoch(uint32_t now)
{
    return base_epoch + (now - base_tick) / 32768u;
}

/* 农历“日”转字形：初一..初十 / 十一..十九 / 二十 / 廿一..廿九 / 三十 */
unsigned cal_lunar_day_glyphs(int ld, uint32_t *cps)
{
    static const uint32_t dig[11] = {0,0x4E00,0x4E8C,0x4E09,0x56DB,0x4E94,0x516D,0x4E03,0x516B,0x4E5D,0x5341};
    unsigned n = 0;
    if (ld <= 0) return 0;
    if (ld <= 10) { cps[n++] = 0x521D; cps[n++] = dig[ld]; }
    else if (ld < 20) { cps[n++] = 0x5341; cps[n++] = dig[ld - 10]; }
    else if (ld == 20) { cps[n++] = 0x4E8C; cps[n++] = 0x5341; }
    else if (ld < 30) { cps[n++] = 0x5EFF; cps[n++] = dig[ld - 20]; }
    else { cps[n++] = 0x4E09; cps[n++] = 0x5341; }
    return n;
}

static evt_timer_t cal_timer;
static bool cal_wake;

static void cal_timer_cb(evt_timer_t *timer, void *param)
{
    (void)timer;
    (void)param;
    cal_wake = true;
}

/* 一次定时最长能睡多久：PMU 定时器 32 位 @32768 Hz，evt_timer 的上限是
 * 2^31-1 tick（约 18.2 小时），这里留余量用 17 小时。 */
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
    struct cal_view view;
    memset(&view, 0, sizeof(view));

    uint32_t epoch = cal_epoch(now);
    view.days = (int32_t)(epoch / 86400u);
    civil_from_days(view.days, &view.year, &view.month, &view.mday);
    view.week = iso_week(view.days);

    int32_t first = view.days - (int32_t)view.mday + 1;
    view.first_wd = (int32_t)((first % 7 + 7 + 4) % 7);      /* 1970-01-01 = Thursday(4) */
    view.month_days = (uint32_t)(days_from_civil(view.year + (view.month == 12),
                                                view.month == 12 ? 1 : view.month + 1, 1) - first);

    {
        int ly = 0, lm = 0, ld = 0, leap = 0;
        view.lunar_ok = cal_lunar(view.year, (int)view.month, (int)view.mday, &ly, &lm, &ld, &leap);
        view.lunar_year = ly;
        view.lunar_month = lm;
        view.lunar_day = ld;
        view.lunar_leap = leap != 0;
    }

    cal_layout_draw(&view, now);
    last_day = view.days;
}

void cal_set_mode(uint8_t m, uint32_t now)
{
    mode = m;
    if (mode == 1) { cal_render(now); cal_arm(now); }
    else if (mode == 0) { extern void od_show_saved_image(uint32_t); od_show_saved_image(now); }
    else if (mode == 2) cal_layout_ruler(now);
}

/* 传图成功 = 屏幕落到图片页。只改状态、不重画：调用方（begin_refresh）已经
 * 用新帧启动了刷新。这样即使上位机没发 0x00A2 0，零点也不会把日历盖回来。
 * 已经挂着的零点定时器留着不删：它到点只会空跑一次，cal_tick 因 mode != 1 丢弃。 */
void cal_note_image_page(void)
{
    mode = 0;
    cal_wake = false;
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
