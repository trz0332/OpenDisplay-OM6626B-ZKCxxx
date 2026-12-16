import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
t=t.replace('#include "boot_font.h"','#include "boot_font.h"\n#include "calendar.h"')
t=t.replace("draw_text(8, 16, 8, line);","draw_text(8, 12, 7, line);")
t=t.replace('draw_text(8, 16, 8, "--:--");','draw_text(8, 12, 7, "--:--");')
t=t.replace("draw_text(8, 78, 2, line);","draw_text(8, 64, 2, line);")
t=t.replace('draw_text(8, 78, 2, "wait BLE set");','draw_text(8, 64, 2, "wait BLE set");')
old='''    static const char *const week[] = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"};
    unsigned wd = (unsigned)((days % 7 + 7 + 4) % 7);   /* 1970-01-01 = Thursday */
    draw_text(8, 96, 1, week[wd]);
    draw_text(60, 96, 1, "HMCLOCK");
    draw_text(8, 106, 1, "BAT 100%");
    fill(0, 118, OD_HEIGHT, 2, INK_RED);
    fill(0, 120, OD_HEIGHT, 2, INK_YELLOW);'''
new='''    static const char *const week[] = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"};
    unsigned wd = (unsigned)((days % 7 + 7 + 4) % 7);   /* 1970-01-01 = Thursday */
    draw_text(8, 84, 1, week[wd]);

    int ly, lmonth, lday, lleap;
    char lunar_line[12];
    if (cal_lunar(year, (int)month, (int)day, &ly, &lmonth, &lday, &lleap)) {
        lunar_line[0] = 'L';
        lunar_line[1] = (char)('0' + lmonth / 10);
        lunar_line[2] = (char)('0' + lmonth % 10);
        lunar_line[3] = '-';
        lunar_line[4] = (char)('0' + lday / 10);
        lunar_line[5] = (char)('0' + lday % 10);
        lunar_line[6] = lleap ? 'R' : '\\0';
        lunar_line[7] = '\\0';
        draw_text(40, 84, 1, lunar_line);
    }

    const char *term = cal_term_name(year, (int)month, (int)day);
    draw_text(8, 96, 1, term ? term : "HMCLOCK");
    draw_text(8, 106, 1, "BAT 100%");
    fill(0, 114, OD_HEIGHT, 3, INK_RED);
    fill(0, 118, OD_HEIGHT, 3, INK_YELLOW);'''
if old not in t:
    raise SystemExit("render block not found")
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
bp=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/build_clock.py")
u=bp.read_text(encoding="utf-8")
u=u.replace('"src/panel.c", "src/clock.c"]','"src/panel.c", "src/clock.c", "src/calendar.c"]')
bp.write_text(u,encoding="utf-8")
print("clock.c patched")
