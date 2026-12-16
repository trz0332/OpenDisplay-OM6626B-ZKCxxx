import re, pathlib
port=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/od_port.h")
b=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/boot.c")
p=port.read_text(encoding="utf-8")
p=p.replace("""enum {
    OD_WIDTH = 104,
    OD_HEIGHT = 212,
    OD_IMAGE_BYTES = ((OD_WIDTH + 3) / 4) * OD_HEIGHT,""","""enum {
    OD_WIDTH = 122,
    OD_HEIGHT = 250,
    OD_STRIDE = 128,
    OD_IMAGE_BYTES = (OD_STRIDE / 4) * OD_HEIGHT,""")
port.write_text(p,encoding="utf-8")
t=b.read_text(encoding="utf-8")
t=t.replace("(OD_HEIGHT - 1u - lx) * OD_WIDTH + ly","(OD_HEIGHT - 1u - lx) * OD_STRIDE + ly")
start=t.index("void od_boot_render(")
end=t.index("\n}", start)+2
new="""void od_boot_render(uint8_t frame[OD_IMAGE_BYTES], const uint8_t address[6])
{
    (void)address;
    memset(frame, 0x55, OD_IMAGE_BYTES);
    draw_text(frame, 6, 4, 1, "ZKONG ESL 122x250");
    fill(frame, 0, 20, OD_HEIGHT, 1, INK_BLACK);
    draw_text(frame, 6, 26, 2, "OD ZKC21B");
    fill(frame, 0, 46, OD_HEIGHT, 1, INK_BLACK);
    draw_text(frame, 6, 52, 1, "STRIDE 128 TEST");
    draw_text(frame, 6, 66, 1, "ABCDEFGHIJKLMNOP");
    fill(frame, 0, 80, OD_HEIGHT, 2, INK_RED);
    fill(frame, 0, 90, OD_HEIGHT, 2, INK_YELLOW);
}"""
t=t[:start]+new+t[end:]
b.write_text(t,encoding="utf-8")
print("patched")
