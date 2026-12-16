import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/ble_upload_test.py")
t=p.read_text(encoding="utf-8")
s=t.index("def make_frame():")
e=t.index("async def main():")
new='''def make_frame():
    """连续 2bpp：按像素流打包，122*250/4 = 7625 字节"""
    out = bytearray()
    total = W * H
    for i in range(0, total, 4):
        b = 0
        for k in range(4):
            idx = i + k
            if idx >= total:
                c = 1
            else:
                y = idx // W
                c = 0 if y < 40 else 2 if y < 80 else 3 if y < 120 else 1
            b |= (c & 3) << (6 - 2 * k)
        out.append(b)
    return bytes(out)


'''
t=t[:s]+new+t[e:]
p.write_text(t,encoding="utf-8")
print("pixel stream packing")
