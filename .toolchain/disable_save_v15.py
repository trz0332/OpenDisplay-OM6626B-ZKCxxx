import pathlib
repo=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B")
p=repo/"targets/om6626/src/protocol.c"
t=p.read_text(encoding="utf-8")
old='''void od_image_save(void)
{
    if (!image_valid) return;
    nvds_put(IMG_NVDS_TAG, (nvds_tag_len_t)sizeof(image), image);
    od_restore_bd_addr();
}'''
new='''void od_image_save(void)
{
    /* 暂时不落盘：NVDS 放 7625 字节会把 BLE 地址记录挤掉，
     * 导致设备名每次重启都变。图片仅保留在 RAM。 */
}'''
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")

h=repo/"targets/om6626/src/od_port.h"
u=h.read_text(encoding="utf-8")
u=u.replace("#define OD_FW_PATCH 14","#define OD_FW_PATCH 15")
h.write_text(u,encoding="utf-8")
print("image save disabled, version 0.1.15")
