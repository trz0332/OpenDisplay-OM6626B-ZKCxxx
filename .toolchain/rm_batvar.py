import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
lines=p.read_text(encoding="utf-8").splitlines(True)
out=[l for l in lines if "battery_mv" not in l]
p.write_text("".join(out),encoding="utf-8")
print("removed", len(lines)-len(out), "line(s)")
