import pathlib

repo = pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p = repo / "targets/om6626/src/protocol.c"
t = p.read_text(encoding="utf-8")

# includes
if '#include "drv_sf.h"' not in t:
    t = t.replace('#include "cal_page.h"', '#include "cal_page.h"\n#include "drv_sf.h"')

start = t.index("#define IMG_NVDS_TAG")
end = t.index("bool od_image_available(void)")

new = '''/* 图片持久化：放在 0x0F3000（NVDS 三个扇区之后的空闲扇区），
 * 不再写 NVDS，避免把 BLE 地址记录擦掉。 */
#define IMG_FLASH_ADDR 0x000F3000u

static uint32_t img_crc(const uint8_t *d, size_t n)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < n; ++i) {
        crc ^= d[i];
        for (unsigned b = 0; b < 8; ++b) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

void od_image_save(void)
{
    if (!image_valid) return;
    uint8_t hdr[8] = {'O', 'D', 'I', 'M', 0, 0, 0, 0};
    uint32_t crc = img_crc(image, sizeof(image));
    hdr[4] = (uint8_t)(sizeof(image) & 0xff);
    hdr[5] = (uint8_t)(sizeof(image) >> 8);
    hdr[6] = (uint8_t)(crc & 0xff);
    hdr[7] = (uint8_t)((crc >> 8) & 0xff);
    drv_sf_erase(OM_SF, 0, IMG_FLASH_ADDR, 0x2000);
    drv_sf_write(OM_SF, 0, IMG_FLASH_ADDR, hdr, sizeof(hdr));
    drv_sf_write(OM_SF, 0, IMG_FLASH_ADDR + sizeof(hdr), image, sizeof(image));
}

bool od_image_load(void)
{
    uint8_t hdr[8];
    drv_sf_read_fast(OM_SF, 0, IMG_FLASH_ADDR, hdr, sizeof(hdr));
    if (hdr[0] != 'O' || hdr[1] != 'D' || hdr[2] != 'I' || hdr[3] != 'M') return false;
    uint32_t len = (uint32_t)hdr[4] | ((uint32_t)hdr[5] << 8);
    if (len != sizeof(image)) return false;
    drv_sf_read_fast(OM_SF, 0, IMG_FLASH_ADDR + sizeof(hdr), image, len);
    uint16_t crc = (uint16_t)(hdr[6] | (hdr[7] << 8));
    if ((uint16_t)img_crc(image, len) != crc) return false;
    image_valid = true;
    return true;
}

'''
t = t[:start] + new + t[end:]

# re-enable save on transfer complete
t = t.replace("    image_valid = true;   /* NVDS 存图会覆盖 BD 地址，暂时关闭 */",
              "    image_valid = true;\n    od_image_save();")

p.write_text(t, encoding="utf-8")

# boot: show saved image if present
m = repo / "targets/om6626/src/main.c"
u = m.read_text(encoding="utf-8")
if "od_image_load()" not in u:
    u = u.replace("    od_show_boot_banner(address, board_now());",
                  "    if (od_image_load()) od_show_saved_image(board_now());\n"
                  "    else od_show_boot_banner(address, board_now());")
m.write_text(u, encoding="utf-8")

# include path for drv_sf.h
b = pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/build_win.py")
s = b.read_text(encoding="utf-8")
if '"hal/driver/common"' not in s:
    s = s.replace('"hal/driver/include", "hal/driver/om6626",', '"hal/driver/include", "hal/driver/common", "hal/driver/om6626",')
b.write_text(s, encoding="utf-8")

print("image persistence -> flash 0x0F3000")
