/* SPDX-License-Identifier: GPL-3.0-only */
/* 日历页的“数据”与“排版”分界：
 *   cal_page.c  负责对时、日期推进、农历换算、定时器 —— 两块板共用
 *   cal_21.c / cal_42.c 负责把 struct cal_view 画到屏上 —— 每块板一份
 */
#ifndef OD_CAL_LAYOUT_H
#define OD_CAL_LAYOUT_H

#include <stdint.h>

enum { CAL_INK_BLACK = 0, CAL_INK_WHITE = 1, CAL_INK_YELLOW = 2, CAL_INK_RED = 3 };

struct cal_view {
    int year;             /* 公历 2026 */
    unsigned month;       /* 1..12 */
    unsigned mday;        /* 1..31 */
    int32_t days;         /* 1970-01-01 起的天数 */
    int week;             /* ISO 周号 1..53 */
    int32_t first_wd;     /* 本月 1 号的星期（0=周日） */
    uint32_t month_days;  /* 本月天数 */
    bool lunar_ok;        /* 农历换算成功 */
    int lunar_year;       /* 农历年（一般等于公历年） */
    int lunar_month;      /* 1..12 */
    int lunar_day;        /* 1..30 */
    bool lunar_leap;      /* 闰月 */
    uint16_t battery_mv;  /* 最近一次电池采样（mV），0 = 未知 */
};

/* 由 board 专用文件实现：整页重画并启动一次刷新。 */
void cal_layout_draw(const struct cal_view *view, uint32_t now);

/* 页面模式 2：调试用的刻度页。 */
void cal_layout_ruler(uint32_t now);

/* 由 cal_page.c 提供：农历“日”转字形（初一..三十），返回字形个数。 */
unsigned cal_lunar_day_glyphs(int ld, uint32_t *cps);

#endif
