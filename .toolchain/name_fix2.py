import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/ble.c")
t=p.read_text(encoding="utf-8")
t=t.replace("scan_response[2 + i * 2]","scan_response[4 + i * 2]").replace("scan_response[3 + i * 2]","scan_response[5 + i * 2]")
p.write_text(t,encoding="utf-8")
print("name index -> after 'OD'")
