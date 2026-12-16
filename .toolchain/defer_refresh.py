import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src")
# 1) ble.c: expose connection state
b=repo/"ble.c"
t=b.read_text(encoding="utf-8")
t=t.replace("bool od_ble_init(const uint8_t address[6])","bool od_ble_connected(void)\n{\n    return connection != NO_CONNECTION;\n}\n\nbool od_ble_init(const uint8_t address[6])")
b.write_text(t,encoding="utf-8")
# 2) clock.h declare
h=repo/"clock.h"
s=h.read_text(encoding="utf-8")
s=s.replace("void od_session_reset(void);","void od_session_reset(void);\n\n/* Implemented in ble.c: true while a central is connected. */\nbool od_ble_connected(void);")
h.write_text(s,encoding="utf-8")
# 3) clock_poll: defer refresh while connected (panel refresh blocks BLE)
c=repo/"clock.c"
u=c.read_text(encoding="utf-8")
u=u.replace("""void clock_poll(uint32_t now)
{
    if (od_panel_busy()) return;""","""void clock_poll(uint32_t now)
{
    /* A full 4-colour refresh blocks long enough to drop the BLE link, so never
     * start one while a central is connected. */
    if (od_ble_connected()) return;
    if (od_panel_busy()) return;""")
c.write_text(u,encoding="utf-8")
print("defer refresh while connected")
