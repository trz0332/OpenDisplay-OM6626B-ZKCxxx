import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/protocol.c")
t=p.read_text(encoding="utf-8")
t=t.replace("if (len == 1 && payload[0] <= 1) {","if (len == 1 && payload[0] <= 2) {")
p.write_text(t,encoding="utf-8")
print("mode 2 allowed")
