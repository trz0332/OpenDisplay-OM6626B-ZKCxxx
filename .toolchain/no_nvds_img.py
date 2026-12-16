import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/protocol.c"
t=p.read_text(encoding="utf-8")
t=t.replace("    image_valid = true;\n    od_image_save();","    image_valid = true;   /* NVDS 存图会覆盖 BD 地址，暂时关闭 */")
p.write_text(t,encoding="utf-8")
m=repo/"targets/om6626/src/main.c"
u=m.read_text(encoding="utf-8")
u=u.replace("    if (od_image_load()) od_show_saved_image(board_now());\n    else od_show_boot_banner(address, board_now());","    od_show_boot_banner(address, board_now());")
m.write_text(u,encoding="utf-8")
print("image persistence disabled, name/address safe")
