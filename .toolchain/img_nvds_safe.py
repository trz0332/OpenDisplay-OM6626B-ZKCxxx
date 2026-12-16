import pathlib

repo = pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")

# ---- protocol.c: NVDS 存图（ROM 实现，不会在执行 flash 时崩溃），存完立刻恢复 BLE 地址 ----
p = repo / "targets/om6626/src/protocol.c"
t = p.read_text(encoding="utf-8")

t = t.replace('#include "om_driver.h"\n\n/* serial-flash API (declared locally: SDK header needs extra config types) */\nextern void drv_sf_read(OM_SF_Type *sf, uint32_t cs, uint32_t addr, void *data, uint32_t length);\nextern void drv_sf_write(OM_SF_Type *sf, uint32_t cs, uint32_t addr, const void *data, uint32_t length);\nextern void drv_sf_erase(OM_SF_Type *sf, uint32_t cs, uint32_t addr, uint32_t length);',
              '#include "nvds.h"')
t = t.replace('#include "nvds.h"\n#include "nvds.h"', '#include "nvds.h"')

start = t.index("/* 图片持久化：放在 0x0F3000")
end = t.index("bool od_image_available(void)")
new = '''/* 图片持久化：存 NVDS（ROM 实现，写入安全）；写完立即恢复 BLE 地址，
 * 因为 nvds_put 大块数据会重排扇区、可能挤掉地址记录。 */
#define IMG_NVDS_TAG ((nvds_tag_id_t)0x00F0)

extern void od_restore_bd_addr(void);

void od_image_save(void)
{
    if (!image_valid) return;
    nvds_put(IMG_NVDS_TAG, (nvds_tag_len_t)sizeof(image), image);
    od_restore_bd_addr();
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

'''
t = t[:start] + new + t[end:]
p.write_text(t, encoding="utf-8")

# ---- main.c: 保存地址副本，供存图后恢复 ----
m = repo / "targets/om6626/src/main.c"
u = m.read_text(encoding="utf-8")
if "od_restore_bd_addr" not in u:
    u = u.replace("int main(void)", '''uint8_t g_bd_addr[6];

void od_restore_bd_addr(void)
{
    nvds_put(NVDS_TAG_BD_ADDRESS, 6, g_bd_addr);
}

int main(void)''')
    u = u.replace("    if (!load_address(address) ||", "    if (!load_address(address) ||")
    u = u.replace("    if (!load_address(address) || omble_init(&stack) != OB_ERROR_NO_ERR ||",
                  "    memcpy(g_bd_addr, address, 6);\n    if (!load_address(address) || omble_init(&stack) != OB_ERROR_NO_ERR ||")
m.write_text(u, encoding="utf-8")
print("nvds storage + address restore")
