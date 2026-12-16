import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/ble_upload_test.py")
t=p.read_text(encoding="utf-8")
t=t.replace("    img = [[1] * W for _ in range(H)]          # white","    img = [[1] * (W + 2) for _ in range(H)]    # white (padded to /4)")
p.write_text(t,encoding="utf-8")
print("padded")
