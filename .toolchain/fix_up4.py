import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/ble_upload_test.py")
t=p.read_text(encoding="utf-8")
t=t.replace("        svc = await client.get_services()","        svc = client.services")
p.write_text(t,encoding="utf-8")
print("bleak api fixed")
