import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/protocol.c"
t=p.read_text(encoding="utf-8")
t=t.replace('#include "cal_page.h"','#include "cal_page.h"\n#include "nvds.h"')
if "img_load" not in t:
    t=t.replace("bool od_image_available(void)",'''#define IMG_NVDS_TAG ((nvds_tag_id_t)0x00F0)

void od_image_save(void)
{
    if (image_valid) nvds_put(IMG_NVDS_TAG, (nvds_tag_len_t)sizeof(image), image);
}

bool od_image_load(void)
{
    nvds_tag_len_t len = (nvds_tag_len_t)sizeof(image);
    if (nvds_get(IMG_NVDS_TAG, &len, image) == NVDS_OK && len == sizeof(image)) {
        image_valid = true;
        return true;
    }
    return false;
}

bool od_image_available(void)''')
t=t.replace("    report_refresh = true;\n    image_valid = true;","    report_refresh = true;\n    image_valid = true;\n    od_image_save();")
p.write_text(t,encoding="utf-8")

m=repo/"targets/om6626/src/main.c"
s=m.read_text(encoding="utf-8")
if "od_image_load" not in s:
    s=s.replace('#include "cal_page.h"','#include "cal_page.h"\nextern bool od_image_load(void);\nextern void od_show_saved_image(uint32_t);')
    s=s.replace("    od_show_boot_banner(address, board_now());","""    if (od_image_load()) od_show_saved_image(board_now());
    else od_show_boot_banner(address, board_now());""")
m.write_text(s,encoding="utf-8")
print("nvds image store added")
