import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_移植总结.md")
t=p.read_text(encoding="utf-8")
t=t.replace(":: 刷 OpenDisplay 移植固件（v0.1.13，验证屏幕/传图用）",":: 刷 OpenDisplay 移植固件（最新：传图 + 日历 + 对时 + NVDS 存图）")
t=t.replace("所有固件共用同一个脚本，只是镜像目录不同：","所有固件共用同一个脚本，只是镜像目录不同。移植固件需先构建一次：\n`cd .toolchain && python build_win.py --i2c 0`，产物在 `OpenDisplay-OM6626B\\targets\\om6626\\build\\i2c0\\`。")
p.write_text(t,encoding="utf-8")
print("comment updated")
