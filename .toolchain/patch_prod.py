import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
# 1) od_port.h
p=repo/"targets/om6626/src/od_port.h"
t=p.read_text(encoding="utf-8")
t=t.replace("""enum {
    OD_WIDTH = 122,
    OD_HEIGHT = 250,
    OD_STRIDE = 128,
    OD_IMAGE_BYTES = (OD_STRIDE / 4) * OD_HEIGHT,""","""enum {
    OD_WIDTH = 122,
    OD_HEIGHT = 250,
    /* Controller RAM row width is 128 pixels; only the first 122 are visible. */
    OD_STRIDE = 128,
    /* Frame layout from the host/protocol: width*height/4, rows packed continuously. */
    OD_IMAGE_BYTES = (OD_WIDTH * OD_HEIGHT + 3) / 4,
    /* Panel buffer actually streamed to the controller: whole bytes per row. */
    OD_PANEL_BYTES = (OD_STRIDE / 4) * OD_HEIGHT,""")
t=t.replace("void od_boot_render(uint8_t frame[OD_IMAGE_BYTES], const uint8_t address[6]);",
            "void od_boot_render(uint8_t frame[OD_PANEL_BYTES], const uint8_t address[6]);")
p.write_text(t,encoding="utf-8")
# 2) boot.c
b=repo/"targets/om6626/src/boot.c"
s=b.read_text(encoding="utf-8")
s=s.replace("static void __attribute__((unused)) draw_qr(uint8_t *frame, const uint8_t address[6])",
            "static void draw_qr(uint8_t *frame, const uint8_t address[6], unsigned x0, unsigned y0)")
s=s.replace("fill(frame, 204 + QR_QUIET + x * QR_SCALE, 43 + QR_QUIET + y * QR_SCALE",
            "fill(frame, x0 + QR_QUIET + x * QR_SCALE, y0 + QR_QUIET + y * QR_SCALE")
start=s.index("void od_boot_render(")
end=s.index("\n}", start)+2
new="""void od_boot_render(uint8_t frame[OD_PANEL_BYTES], const uint8_t address[6])
{
    static const char hex[] = "0123456789ABCDEF";
    char identity[] = "ID: OD000000";
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t byte = address[2 - i];
        identity[6 + i * 2] = hex[byte >> 4];
        identity[7 + i * 2] = hex[byte & 15];
    }

    memset(frame, 0x55, OD_PANEL_BYTES);
    draw_text(frame, 6, 4, 1, "ZKONG ESL");
    draw_text(frame, 6, 14, 2, "OD ZKC21B");
    fill(frame, 0, 30, OD_HEIGHT, 1, INK_BLACK);
    draw_text(frame, 6, 36, 1, "URL: OpenDisplay.org");
    draw_text(frame, 6, 48, 2, identity);
    draw_text(frame, 6, 64, 1, "FW: " STRINGIFY(OD_FW_MAJOR) "." STRINGIFY(OD_FW_MINOR) "." STRINGIFY(OD_FW_PATCH));
    draw_text(frame, 6, 76, 1, "122x250 BWRY");
    draw_qr(frame, address, 168, 32);
    static const uint8_t inks[4] = {INK_BLACK, INK_WHITE, INK_YELLOW, INK_RED};
    const unsigned band = OD_HEIGHT / 4u;
    for (unsigned i = 0; i < 4; ++i) {
        unsigned width = (i == 3u) ? OD_HEIGHT - 3u * band : band;
        fill(frame, i * band, 108, width, 10, inks[i]);
    }
}"""
s=s[:start]+new+s[end:]
b.write_text(s,encoding="utf-8")
# 3) protocol.c
pr=repo/"targets/om6626/src/protocol.c"
c=pr.read_text(encoding="utf-8")
c=c.replace("static uint8_t image[OD_IMAGE_BYTES];","""static uint8_t image[OD_IMAGE_BYTES];
static uint8_t panel_frame[OD_PANEL_BYTES];

/* The host sends 122 px rows packed continuously (30.5 bytes/row); the
 * controller consumes 32-byte rows, so expand each row into the panel layout. */
static void repack_panel_frame(void)
{
    memset(panel_frame, 0x55, OD_PANEL_BYTES);
    for (unsigned row = 0; row < OD_HEIGHT; ++row) {
        for (unsigned col = 0; col < OD_WIDTH; ++col) {
            unsigned src = (row * OD_WIDTH + col) * 2u;
            unsigned dst = (row * OD_STRIDE + col) * 2u;
            uint8_t value = (uint8_t)((image[src >> 3] >> (6 - (src & 7))) & 3u);
            uint8_t *target = &panel_frame[dst >> 3];
            unsigned shift = 6 - (dst & 7);
            *target = (uint8_t)((*target & ~(3u << shift)) | (value << shift));
        }
    }
}""")
c=c.replace("""    report_refresh = true;
    od_panel_start(image, now);""","""    report_refresh = true;
    repack_panel_frame();
    od_panel_start(panel_frame, now);""")
c=c.replace("""    od_boot_render(image, address);
    od_panel_start(image, now);""","""    od_boot_render(panel_frame, address);
    od_panel_start(panel_frame, now);""")
pr.write_text(c,encoding="utf-8")
print("patched ok")
