import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
t=t.replace("    if (od_image_load()) od_show_saved_image(board_now());\n    else od_show_boot_banner(address, board_now());","    od_show_boot_banner(address, board_now());")
p.write_text(t,encoding="utf-8")
print("reverted to previous build (no boot image load)")
