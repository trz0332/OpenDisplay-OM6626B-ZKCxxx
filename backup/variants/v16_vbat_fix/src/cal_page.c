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
#include "board.h"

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


/* ==== 电池 / VCC 电压采样（Pin30 = GPIO12 / ADC06）=======================
 *
 * 硬件：Pin30（GPIO12）直接接 VCC，只挂一颗对地滤波电容，没有外部分压。
 *
 * 实测（本板，2026-12-10，CR2032 VCC=3.00V 用万用表量）：
 *   GPIO12 通道 raw = 0x33A8 = 13224；内部 VBAT 通道 raw 也是 13224
 *   （Pin30 == VCC，两路测的是同一个节点，结果一致 → 通路正常）。
 *   => 1 个 raw LSB = 3000mV / 13224 = 0.22686 mV
 *   => 32768 raw ≈ 7.44V，满量程（65536）≈ 14.9V
 *
 * 注意 CHx_DATA 是 16 位、低 4 位是小数（12 位码值 = raw >> 4），
 * 结果寄存器按“序列槽位”写：单通道转换落在 CH_0_DATA，而
 * ADC_DBG0.CH_ID_SMP / DATA_RDY_VECT 用的是“通道号”。旧代码读死 CH_0
 * 本身没错，但换算系数和通道选择都有问题，见下面三条。
 *
 * 以前读数一直不对的三个原因：
 *   1) 换算系数：旧代码用 2048 码 ↔ 3.6V 再乘 2.09/2.28 凑，只在 3.3V
 *      附近近似成立；换成实测系数后 3.0V / 3.3V 都准。
 *   2) drv_adc_read() 内部的 mV = raw * 1000 / 2048 是按“2048 码 = 1000mV”
 *      写的，和实际差 ~2.2 倍，不能直接用，只拿它触发转换。
 *   3) DAIF.PD_CFG0 的 bit21 CALI_EN_VBAT 复位后是 1，会把 ADC 输入切到
 *      内部基准，读到的是一个固定值，必须清掉。
 *
 * 采样按 FAE 例程的要求丢弃前几次转换，再取中位数，避免首次转换的残留值。
 * ----------------------------------------------------------------------- */
#define VBAT_CH          ADC_CH_GPIO12   /* Pin30 / GPIO12 = ADC06，通道位 1<<9 */
#define VBAT_CH_INDEX    9
#define VBAT_PAD         12

/* 备用通道：芯片内部的 VBAT 检测通路（原厂固件就是用这一路算电量的）。
 * 若 GPIO12 引脚通路读数不合理（低于芯片最低工作电压 1.71V），自动改用它。
 * 两路在本板实测一致（都读到 13224），正常不会触发。 */
#define VBAT_ALT_CH      ADC_CH_VBAT
#define VBAT_ALT_INDEX   1
#define VBAT_MIN_VALID_RAW  7400u        /* 约 1.68V；低于它只可能是读错了通道 */

/* raw(16 位) -> mV：实测 13224 码 = 3000mV（VCC 用万用表量的） */
#define VBAT_MV_NUM      3000u
#define VBAT_MV_DEN      13224u

/* 单点校准（千分比）：把万用表读数 / 本固件读数 x1000 填进来即可，
 * 例如显示 3.20V 而万用表是 3.30V -> 1031。默认 1000 不修正。 */
#define VBAT_TRIM_PM     1000u

#define VBAT_DISCARD     4               /* 丢弃前几次转换（首次结果无效） */
#define VBAT_SAMPLES     8               /* 参与中位数的转换次数 */
#define VBAT_PERIOD      OD_TICKS(30000u)/* 30s 重采一次，给 BLE MSD 用 */

/* 调试开关：1 = 日历页电压后面显示原始码值（如 "3.27V 7EB8"），
 * 用来确认采样通道和换算；确认无误后改回 0。 */
#ifndef CAL_VBAT_DEBUG_RAW
#define CAL_VBAT_DEBUG_RAW 0
#endif

volatile int16_t vbat_boot_mv;
volatile uint32_t vbat_boot_code;
volatile uint32_t vbat_boot_ch0, vbat_boot_ch9, vbat_boot_dbg0;
volatile uint32_t vbat_boot_cfg0, vbat_boot_cfg2, vbat_boot_daif;
volatile int vbat_boot_err;

static bool vbat_use_alt;
static uint32_t vbat_next_sample;

static const pin_config_t vbat_pin_cfg = {
    VBAT_PAD, {PINMUX_PAD12_INPUT_MODE_CFG}, PMU_PIN_MODE_FLOAT, PMU_PIN_DRIVER_CURRENT_NORMAL
};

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

static volatile uint32_t *const gpadc = (volatile uint32_t *)OM_GPADC_BASE;

static void vbat_delay_ms(unsigned ms)
{
    uint32_t start = board_now();
    while (board_now() - start < OD_TICKS(ms)) { }
}

static void vbat_adc_config(uint16_t channel)
{
    drv_adc_config_t cfg = {
        .channel = channel,
        .mode = ADC_MODE_SINGLE,
        .gain = ADC_GAIN_1_3,
        .sampling_cycles = ADC_SAMPLING_CYCLES_128,
        .sum_num = ADC_SUM_NUM_256,
    };
    drv_adc_init(&cfg);
}

/* 触发一次转换，返回本次转换结果的原始码值。
 *
 * 结果寄存器按通道号索引（GPIO12 -> CH_9_DATA、VBAT -> CH_1_DATA），这也是
 * SDK 的 ISR、drv_adc_calibrate() 和原厂固件统一的做法。为了兼容“按序列
 * 槽位写 CH_0”的情况，再用 ADC_DBG0.DATA_RDY_VECT（每个通道 1 位，标出刚
 * 更新的数据寄存器）交叉确认——旧代码正是读死了 CH_0，才一直拿到上电残留值。 */
static bool vbat_convert(uint16_t channel, int ch_index, uint32_t *raw)
{
    int16_t scratch = 0;
    if (drv_adc_read(channel, &scratch, 1) != OM_ERROR_OK) return false;

    uint32_t rdy = (gpadc[0x58 / 4] & GPADC_DATA_RDY_VECT_MASK) >> GPADC_DATA_RDY_VECT_POS;
    int idx = ch_index;
    if (rdy && !(rdy & (1u << ch_index))) {
        /* 通道位没置起：只认“唯一一个”被置起的位，避免撞上残留标志 */
        int only = -1;
        for (int i = 0; i < 12; ++i) {
            if (!(rdy & (1u << i))) continue;
            if (only >= 0) { only = -1; break; }
            only = i;
        }
        if (only >= 0) idx = only;
    }
    uint32_t code = gpadc[0x20 / 4 + (uint32_t)idx] & 0xFFFFu;
    if (code == 0 && idx != 0) {
        /* 槽位式映射的兜底：该通道寄存器还是空的，结果在 CH_0 */
        code = gpadc[0x20 / 4] & 0xFFFFu;
    }
    *raw = code;
    return code != 0xFFFFu;          /* 0xFFFF = 饱和/无效 */
}

/* 丢前几次转换后取中位数（对 RF 突发和毛刺最稳） */
static uint32_t vbat_collect(uint16_t channel, int ch_index)
{
    uint16_t codes[VBAT_SAMPLES];
    int n = 0;
    for (int i = 0; i < VBAT_DISCARD + VBAT_SAMPLES; ++i) {
        uint32_t raw = 0;
        if (vbat_convert(channel, ch_index, &raw) && i >= VBAT_DISCARD) codes[n++] = (uint16_t)raw;
        for (volatile int d = 0; d < 2000; ++d) { }
    }
    for (int i = 1; i < n; ++i) {
        uint16_t key = codes[i];
        int j = i - 1;
        while (j >= 0 && codes[j] > key) { codes[j + 1] = codes[j]; --j; }
        codes[j + 1] = key;
    }
    return n ? codes[n / 2] : 0;
}

/* 采样一次并换算成 mV，结果写进 vbat_boot_mv / vbat_boot_code。 */
static void vbat_sample(void)
{
    uint32_t raw;
    if (vbat_use_alt) {
        raw = vbat_collect(VBAT_ALT_CH, VBAT_ALT_INDEX);
    } else {
        raw = vbat_collect(VBAT_CH, VBAT_CH_INDEX);
        if (raw < VBAT_MIN_VALID_RAW) {
            /* GPIO12 读到低于 1.71V：芯片还在跑，说明这一路没采对，换内部 VBAT 通道 */
            vbat_use_alt = true;
            vbat_adc_config(VBAT_ALT_CH);
            raw = vbat_collect(VBAT_ALT_CH, VBAT_ALT_INDEX);
        }
    }

    vbat_boot_code = raw;
    vbat_boot_mv = (int16_t)((uint64_t)raw * VBAT_MV_NUM * VBAT_TRIM_PM /
                             ((uint64_t)VBAT_MV_DEN * 1000u));
}

void cal_vbat_probe_boot(void)
{
    int16_t scratch = 0;

    /* Pin30 设成模拟输入：光写 pinmux 不够，pad 必须是高阻（FLOAT），
     * 否则数字驱动/上下拉会把 1/3 分压后的电压拉偏。 */
    drv_pin_init(&vbat_pin_cfg, 1);
    vbat_adc_config(VBAT_CH);
    /* DAIF.PD_CFG0：bit5 = 0（VBAT 走单端输入），bit21 = 0
     * （CALI_EN_VBAT 复位为 1，会把输入切到内部基准，读固定值）。 */
    *(volatile uint32_t *)0x400A0000u &= ~((1u << 5) | (1u << 21));

    /* ADC 上电后基准/输入通路要几十毫秒才稳，第一次转换会明显偏低，
     * 先等稳再采（否则开机那一次会读到偏低的电压）。 */
    vbat_delay_ms(100);

    vbat_boot_err = (int)drv_adc_read(VBAT_CH, &scratch, 1);
    vbat_use_alt = false;
    vbat_sample();

    vbat_boot_cfg0 = gpadc[0x0C / 4];
    vbat_boot_cfg2 = gpadc[0x14 / 4];
    vbat_boot_dbg0 = gpadc[0x58 / 4];
    vbat_boot_ch0  = gpadc[0x20 / 4];
    vbat_boot_ch9  = gpadc[0x20 / 4 + VBAT_CH_INDEX];
    vbat_boot_daif = *(volatile uint32_t *)0x400A0000u;
    vbat_next_sample = 0;
}

/* 主循环里定期重采：日历页只在零点重绘，但 BLE MSD 每次都取最新电压。 */
void cal_battery_poll(uint32_t now)
{
    if (vbat_next_sample && (int32_t)(now - vbat_next_sample) < 0) return;
    vbat_next_sample = now + VBAT_PERIOD;
    vbat_sample();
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
        char vb[14];
        int n = 0;
        vb[n++] = (char)('0' + (mv / 1000) % 10);
        vb[n++] = '.';
        vb[n++] = (char)('0' + (mv / 100) % 10);
        vb[n++] = (char)('0' + (mv / 10) % 10);
        vb[n++] = 'V';
#if CAL_VBAT_DEBUG_RAW
        /* 调试：电压后面带原始码值，用来核对采样通道/换算是否正确 */
        vb[n++] = ' ';
        for (int shift = 12; shift >= 0; shift -= 4)
            vb[n++] = "0123456789ABCDEF"[(vbat_boot_code >> shift) & 0xFu];
#endif
        vb[n] = 0;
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
