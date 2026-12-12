#include "calendar.h"
#include "calendar_data.h"

static int32_t days_from_civil(int y, unsigned m, unsigned d)
{
    y -= m <= 2;
    const int era = (y >= 0 ? y : y - 399) / 400;
    const unsigned yoe = (unsigned)(y - era * 400);
    const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + (int)doe - 719468;
}

static int32_t lunar_year_start(int idx)
{
    unsigned md = lunar_new_year[idx];
    return days_from_civil(1900 + idx, (md >> 8) & 0xffu, md & 0xffu);
}

bool cal_lunar(int y, int m, int d, int *ly, int *lm, int *ld, int *is_leap)
{
    if (y < 1900 || y > 2099) return false;
    int32_t day = days_from_civil(y, (unsigned)m, (unsigned)d);
    int idx = y - 1900;
    int32_t start = lunar_year_start(idx);
    if (day < start) {
        if (--idx < 0) return false;
        start = lunar_year_start(idx);
    } else if (idx + 1 < 200 && day >= lunar_year_start(idx + 1)) {
        ++idx;
        start = lunar_year_start(idx);
    }

    int leap = lunar_leap[idx];
    int month_no[13], month_leap[13], n = 0;
    for (int mm = 1; mm <= 12; ++mm) {
        month_no[n] = mm; month_leap[n] = 0; ++n;
        if (leap == mm) { month_no[n] = mm; month_leap[n] = 1; ++n; }
    }

    int32_t remaining = day - start;
    for (int i = 0; i < n; ++i) {
        unsigned bit = month_leap[i] ? 12u : (unsigned)(month_no[i] - 1);
        int len = (lunar_months[idx] & (1u << bit)) ? 30 : 29;
        if (remaining < len) {
            if (ly) *ly = 1900 + idx;
            if (lm) *lm = month_no[i];
            if (ld) *ld = (int)remaining + 1;
            if (is_leap) *is_leap = month_leap[i];
            return true;
        }
        remaining -= len;
    }
    return false;
}

static const char *const term_names[24] = {
    "XIAOHAN", "DAHAN", "LICHUN", "YUSHUI", "JINGZHE", "CHUNFEN",
    "QINGMING", "GUYU", "LIXIA", "XIAOMAN", "MANGZHONG", "XIAZHI",
    "XIAOSHU", "DASHU", "LIQIU", "CHUSHU", "BAILU", "QIUFEN",
    "HANLU", "SHUANGJIANG", "LIDONG", "XIAOXUE", "DAXUE", "DONGZHI",
};

int cal_term_index(int y, int m, int d)
{
    if (y < 2000 || y > 2099) return -1;
    for (int i = 0; i < 24; ++i) {
        if (1 + i / 2 == m && term_day[y - 2000][i] == d) return i;
    }
    return -1;
}

const char *cal_term_name(int y, int m, int d)
{
    int i = cal_term_index(y, m, d);
    return i < 0 ? 0 : term_names[i];
}
