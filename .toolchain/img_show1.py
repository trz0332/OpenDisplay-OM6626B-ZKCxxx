import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/protocol.c"
t=p.read_text(encoding="utf-8")
if "od_show_saved_image" not in t:
    t=t.replace("void od_receive(const uint8_t *value, size_t size, uint16_t capacity, uint32_t now)",'''bool od_image_available(void)
{
    return transfer.written == sizeof(image) || image_ready;
}

void od_show_saved_image(uint32_t now)
{
    uint8_t saved[sizeof(image)];
    memcpy(saved, image, sizeof(image));
    repack_panel_frame_from(saved);
    od_panel_start(panel_frame, now);
}

void od_receive(const uint8_t *value, size_t size, uint16_t capacity, uint32_t now)''')
p.write_text(t,encoding="utf-8")
print("stub added")
