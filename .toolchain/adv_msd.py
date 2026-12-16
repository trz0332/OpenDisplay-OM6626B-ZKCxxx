import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/ble.c")
t=p.read_text(encoding="utf-8")
old='''/* Device name goes in the primary advertisement because Web Bluetooth filters on
 * name; the 16-byte MSD moves to the scan response to stay inside 31 bytes. */
static uint8_t advertisement[] = {
    2, 0x01, 0x06,
    9, 0x09, 'O', 'D', '0', '0', '0', '0', '0', '0',   /* "ODxxxxxx", patched in od_ble_init */
    3, 0x03, OD_COMPANY_ID & 0xff, OD_COMPANY_ID >> 8,
};
static uint8_t scan_response[18] = {17, 0xff};'''
new='''/* Primary advertisement (31 bytes exactly): flags + 16-byte MSD + device name.
 * MSD must be in the advertisement (not the scan response) so Home Assistant /
 * py-opendisplay discover the device; Web Bluetooth still matches on the name. */
static uint8_t advertisement[] = {
    2, 0x01, 0x06,
    17, 0xff, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,   /* MSD, filled in od_ble_poll */
    9, 0x09, 'O', 'D', '0', '0', '0', '0', '0', '0',           /* name, patched in od_ble_init */
};
static uint8_t scan_response[] = {3, 0x03, OD_COMPANY_ID & 0xff, OD_COMPANY_ID >> 8};'''
assert old in t
t=t.replace(old,new)
t=t.replace("advertisement[7 + i * 2]","advertisement[21 + i * 2]").replace("advertisement[8 + i * 2]","advertisement[22 + i * 2]")
t=t.replace("memcpy(scan_response + 2, &msd, sizeof(msd));","memcpy(advertisement + 5, &msd, sizeof(msd));")
p.write_text(t,encoding="utf-8")
print("MSD moved into primary adv, name kept")
