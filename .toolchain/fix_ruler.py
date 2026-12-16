import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/send_ruler.py")
t=p.read_text(encoding="utf-8")
t=t.replace("        ch=c.services.get_service(SERVICE).characteristics[0]",
"""        ch=None
        for s in c.services:
            if s.uuid.lower()==SERVICE: ch=s.characteristics[0]
        if ch is None: print('service not found'); return 1""")
p.write_text(t,encoding="utf-8")
print("fixed")
