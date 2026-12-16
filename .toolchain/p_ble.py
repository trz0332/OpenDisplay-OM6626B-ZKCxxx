import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
b=repo/"targets/om6626/src/ble.c"
t=b.read_text(encoding="utf-8")
t=t.replace("""static uint8_t advertisement[25] = {
    2, 0x01, 0x06,
    17, 0xff, /* 16-byte MSD */
    [21] = 3, [22] = 0x03, [23] = OD_COMPANY_ID & 0xff, [24] = OD_COMPANY_ID >> 8,
};
static uint8_t scan_response[] = {10, 0x09, 'O', 'D', '-', 'Z', 'K', 'C', '2', '6', 'B'};""",
"""/* Device name goes in the primary advertisement because Web Bluetooth filters on
 * name; the 16-byte MSD moves to the scan response to stay inside 31 bytes. */
static uint8_t advertisement[] = {
    2, 0x01, 0x06,
    9, 0x09, 'O', 'D', '0', '0', '0', '0', '0', '0',   /* "ODxxxxxx", patched in od_ble_init */
    3, 0x03, OD_COMPANY_ID & 0xff, OD_COMPANY_ID >> 8,
};
static uint8_t scan_response[18] = {17, 0xff};""")
t=t.replace("""    memcpy(local_address, address, sizeof(local_address));""",
"""    memcpy(local_address, address, sizeof(local_address));
    static const char hex[] = "0123456789ABCDEF";
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t byte = address[2 - i];
        advertisement[5 + i * 2] = (uint8_t)hex[byte >> 4];
        advertisement[6 + i * 2] = (uint8_t)hex[byte & 15];
    }""")
t=t.replace("memcpy(advertisement + 5, &msd, sizeof(msd));","memcpy(scan_response + 2, &msd, sizeof(msd));")
b.write_text(t,encoding="utf-8")
h=repo/"targets/om6626/src/od_port.h"
u=h.read_text(encoding="utf-8")
u=u.replace("#define OD_FW_PATCH 11","#define OD_FW_PATCH 12")
h.write_text(u,encoding="utf-8")
print("ble.c patched:", "ODxxxxxx" in t, "scan_response[18]" in t)
