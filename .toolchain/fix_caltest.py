import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/cal_test.py")
t=p.read_text(encoding="utf-8")
t=t.replace("        svc = await c.get_services()","        svc = c.services")
p.write_text(t,encoding="utf-8")
print("fixed")
