import re
from lunardate import LunarDate

h = open(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/calendar_data.h", encoding="utf-8").read()


def arr(name, n):
    m = re.search(name + r"\[[^]]*\]\s*=\s*\{(.*?)\};", h, re.S)
    vals = [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\d+", m.group(1))]
    return vals[:n]


ny = arr("lunar_new_year", 200)
leap = arr("lunar_leap", 200)
mon = arr("lunar_months", 200)


def d2c(y, m, d):
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def start(i):
    md = ny[i]
    return d2c(1900 + i, (md >> 8) & 0xFF, md & 0xFF)


def conv(y, m, d):
    day = d2c(y, m, d)
    i = y - 1900
    s = start(i)
    if day < s:
        i -= 1
        s = start(i)
    elif i + 1 < 200 and day >= start(i + 1):
        i += 1
        s = start(i + 1)
    lp = leap[i]
    months = []
    for mm in range(1, 13):
        months.append((mm, 0))
        if lp == mm:
            months.append((mm, 1))
    rem = day - s
    for mm, is_lp in months:
        bit = 12 if is_lp else mm - 1
        ln = 30 if (mon[i] >> bit) & 1 else 29
        if rem < ln:
            return 1900 + i, mm, rem + 1, is_lp
        rem -= ln


tests = [(2026, 12, 7), (2025, 7, 25), (2024, 2, 10), (2023, 1, 22), (2026, 2, 17), (2025, 1, 29), (2000, 2, 5)]
for y, m, d in tests:
    got = conv(y, m, d)
    exp = LunarDate.from_solar_date(y, m, d)
    ok = got[0] == exp.year and got[1] == exp.month and got[2] == exp.day and bool(got[3]) == bool(exp.isLeapMonth)
    print(f"{y}-{m:02d}-{d:02d}  calc={got}  ref=({exp.year},{exp.month},{exp.day},{exp.isLeapMonth})  {'OK' if ok else 'MISMATCH'}")
