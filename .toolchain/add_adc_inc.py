import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/build_clock.py")
t=p.read_text(encoding="utf-8")
t=t.replace('"hal/driver/include", "hal/device/include",','"hal/driver/include", "hal/driver/om6626", "hal/device/include",')
p.write_text(t,encoding="utf-8")
print("include path added")
