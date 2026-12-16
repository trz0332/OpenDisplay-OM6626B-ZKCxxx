import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/protocol.c"
t=p.read_text(encoding="utf-8")
t=t.replace('#include "board.h"','#include "board.h"\n#include "cal_page.h"') if '#include "cal_page.h"' not in t else t
anchor="    case CMD_PARTIAL_WRITE_START: {"
add='''    case 0x00A0: {   /* vendor: set time, 10-byte CTS layout */
        if (len == 10) { cal_set_time(payload, now); reply(RESP_ACK, opcode); }
        else reply(RESP_NACK, opcode);
        break;
    }
    case 0x00A2: {   /* vendor: page mode, 0 = image, 1 = calendar */
        if (len == 1 && payload[0] <= 1) {
            cal_set_mode(payload[0], now);
            reply(RESP_ACK, opcode);
        } else reply(RESP_NACK, opcode);
        break;
    }
'''
assert anchor in t
t=t.replace(anchor, add+anchor,1)
p.write_text(t,encoding="utf-8")

m=repo/"targets/om6626/src/main.c"
s=m.read_text(encoding="utf-8")
s=s.replace('#include "board.h"','#include "board.h"\n#include "cal_page.h"')
s=s.replace('''        od_panel_poll(now);
        bool pending = od_ble_poll(now);''','''        od_panel_poll(now);
        cal_tick(now);
        bool pending = od_ble_poll(now);''')
m.write_text(s,encoding="utf-8")

b=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/build_win.py")
u=b.read_text(encoding="utf-8")
if '"src/calendar.c"' not in u:
    u=u.replace('"src/panel.c", "src/protocol.c"]','"src/panel.c", "src/protocol.c", "src/calendar.c", "src/cal_page.c"]')
b.write_text(u,encoding="utf-8")
print("protocol/main/build patched")
