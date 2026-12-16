import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
t=t.replace("    od_show_boot_banner(address, board_now());   /* 读回逻辑暂时关闭，先验证保存 */","    if (od_image_load()) od_show_saved_image(board_now());\n    else od_show_boot_banner(address, board_now());")
p.write_text(t,encoding="utf-8")
print("load re-enabled")
