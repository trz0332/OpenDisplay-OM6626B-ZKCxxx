import pathlib
src=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src")
b=src/"ble.c"
t=b.read_text(encoding="utf-8")
t=t.replace('#include "board.h"','#include "board.h"\n#include "clock.h"') if '#include "clock.h"' not in t else t
t=t.replace("""static const uint8_t uuid[] = {OD_COMPANY_ID & 0xff, OD_COMPANY_ID >> 8};""",
"""/* Current Time Service 0x1805 with the Current Time characteristic 0x2A2B. */
static const uint8_t uuid[] = {0x05, 0x18};
static const uint8_t time_uuid[] = {0x2b, 0x2a};""")
t=t.replace("""    {uuid, OB_UUID_16BIT, OB_ATT_PROP_WRITE | OB_ATT_PROP_WRITE_CMD | OB_ATT_PROP_NTF, 0, 0},""",
"""    {time_uuid, OB_UUID_16BIT, OB_ATT_PROP_READ | OB_ATT_PROP_WRITE | OB_ATT_PROP_WRITE_CMD, 0, 0},""")
t=t.replace("""            od_receive(evt->gatt.write_req.data, evt->gatt.write_req.len,
                       att_capacity(), board_now());""",
"""            clock_set_time(evt->gatt.write_req.data, evt->gatt.write_req.len);""")
b.write_text(t,encoding="utf-8")
m=src/"main.c"
s=m.read_text(encoding="utf-8")
s=s.replace('#include "board.h"','#include "board.h"\n#include "clock.h"')
s=s.replace("    od_show_boot_banner(address, board_now());","    clock_init();")
s=s.replace("""        uint32_t now = board_now();
        od_panel_poll(now);
        bool pending = od_ble_poll(now);""","""        uint32_t now = board_now();
        od_panel_poll(now);
        clock_poll(now);
        bool pending = od_ble_poll(now);""")
m.write_text(s,encoding="utf-8")
bp=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/build_clock.py")
u=bp.read_text(encoding="utf-8")
u=u.replace('APP_C = ["src/main.c", "src/ble.c", "src/board.c", "src/boot.c", "src/led.c",\n         "src/panel.c", "src/protocol.c"]',
            'APP_C = ["src/main.c", "src/ble.c", "src/board.c", "src/led.c",\n         "src/panel.c", "src/clock.c"]')
u=u.replace('    if args.i2c:\n        app_c.append("src/nfc.c")','')
bp.write_text(u,encoding="utf-8")
print("patched; APP_C line:", [l for l in u.splitlines() if l.startswith("APP_C")])
