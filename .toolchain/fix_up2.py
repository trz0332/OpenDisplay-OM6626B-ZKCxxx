import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/ble_upload_test.py")
t=p.read_text(encoding="utf-8")
s=t.index("def make_frame():")
e=t.index("async def main():")
new='''def make_frame():
    """连续 2bpp 打包：122x250 -> 7625 字节"""
    out = bytearray()
    for y in range(H):
        if y < 40: c = 0
        elif y < 80: c = 2
        elif y < 120: c = 3
        else: c = 1
        for x in range(0, W, 4):
            b = 0
            for k in range(4):
                b |= (c & 3) << (6 - 2 * k)
            out.append(b)
    return bytes(out)


'''
t=t[:s]+new+t[e:]
p.write_text(t,encoding="utf-8")
print("continuous packing")
