import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/ble.c")
t=p.read_text(encoding="utf-8")
start=t.index("/* Primary advertisement")
end=t.index("static uint8_t local_address[6];")
new='''/* 原版布局：广播包 = flags + MSD + 服务 UUID；名字放 scan response */
static uint8_t advertisement[] = {
    2, 0x01, 0x06,
    17, 0xff, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,   /* MSD，运行期填充 */
    3, 0x03, OD_COMPANY_ID & 0xff, OD_COMPANY_ID >> 8,
};
static uint8_t scan_response[] = {9, 0x09, 'O', 'D', '0', '0', '0', '0', '0', '0'};

'''
t=t[:start]+new+t[end:]
t=t.replace("advertisement[21 + i * 2]","scan_response[5 + i * 2]").replace("advertisement[22 + i * 2]","scan_response[6 + i * 2]")
p.write_text(t,encoding="utf-8")
print("restored upstream adv layout")
