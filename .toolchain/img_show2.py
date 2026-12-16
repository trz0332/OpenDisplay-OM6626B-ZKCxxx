import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/protocol.c"
t=p.read_text(encoding="utf-8")
start=t.index("bool od_image_available(void)")
end=t.index("void od_receive(const uint8_t *value")
fixed='''bool od_image_available(void)
{
    return image_valid;
}

void od_show_saved_image(uint32_t now)
{
    if (!image_valid) return;
    repack_panel_frame();
    od_panel_start(panel_frame, now);
}

'''
t=t[:start]+fixed+t[end:]
if "static bool image_valid" not in t:
    t=t.replace("static uint8_t panel_frame[OD_PANEL_BYTES];","static uint8_t panel_frame[OD_PANEL_BYTES];\nstatic bool image_valid;")
t=t.replace("    report_refresh = true;\n    repack_panel_frame();","    report_refresh = true;\n    image_valid = true;\n    repack_panel_frame();")
p.write_text(t,encoding="utf-8")

c=repo/"targets/om6626/src/cal_page.c"
s=c.read_text(encoding="utf-8")
s=s.replace("    else if (mode == 2) cal_render_ruler(now);","    else if (mode == 0) { extern void od_show_saved_image(uint32_t); od_show_saved_image(now); }\n    else if (mode == 2) cal_render_ruler(now);")
c.write_text(s,encoding="utf-8")
print("image re-show wired")
