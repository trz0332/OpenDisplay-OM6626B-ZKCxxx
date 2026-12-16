import pathlib
from PIL import Image, ImageDraw, ImageFont

# 在原有 19 字基础上补 七/八/九：农历日期（初七、廿八、初九…）会用到，
# 原来的子集缺这三个字，会画成空白。
chars = sorted(set("日一二三四五六七八九年月农历周廿初十冬腊闰正"), key=ord)
font = ImageFont.truetype(r"C:/Windows/Fonts/msyh.ttc", 16)
out = ["/* generated: calendar CJK subset */", "#ifndef CJK_CAL_H", "#define CJK_CAL_H", "#include <stdint.h>", ""]
out.append("#define CJK_CAL_N %d" % len(chars))
out.append("static const uint16_t cjk_cal_cp[CJK_CAL_N] = {" + ", ".join("0x%04X" % ord(c) for c in chars) + "};")
out.append("static const uint8_t cjk_cal_bitmap[CJK_CAL_N][32] = {")
for c in chars:
    img = Image.new("1", (24, 24), 0)
    d = ImageDraw.Draw(img)
    d.text((12, 12), c, font=font, fill=1, anchor="mm")
    img = img.crop((4, 4, 20, 20))
    rows = []
    for y in range(16):
        hi = lo = 0
        for x in range(16):
            if img.getpixel((x, y)):
                if x < 8:
                    hi |= 0x80 >> x
                else:
                    lo |= 0x80 >> (x - 8)
        rows += [hi, lo]
    out.append("  {" + ", ".join("0x%02X" % b for b in rows) + "},")
out += ["};", "", "#endif"]
pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/cjk_cal.h").write_text(
    "\n".join(out) + "\n", encoding="utf-8")
print("glyphs", len(chars), "".join(chars))
