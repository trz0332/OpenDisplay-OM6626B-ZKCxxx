import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_移植总结.md")
t=p.read_text(encoding="utf-8")
old_path="D:\\Seafile\\OM6626B\\backup\\variants\\122x250_v13"
new_path="D:\\Seafile\\OM6626B\\OpenDisplay-OM6626B\\targets\\om6626\\build\\i2c0"
t=t.replace(old_path,new_path)
t=t.replace("`backup\\variants\\122x250_v13`","`OpenDisplay-OM6626B\\targets\\om6626\\build\\i2c0`")
t=t.replace("| OpenDisplay 移植固件 | `OpenDisplay-OM6626B\\targets\\om6626\\build\\i2c0` | **`0x2446`**（OpenDisplay 私有服务） | `ZKC21B 122x250` + 版本号 `FW 0.1.13` |",
            "| OpenDisplay 移植固件（最新，含日历/NVDS） | `OpenDisplay-OM6626B\\targets\\om6626\\build\\i2c0` | **`0x2446`**（含 `0x00A0` 对时、`0x00A2` 页面切换） | 日历页 / 图片页 |")
p.write_text(t,encoding="utf-8")
print("doc path updated")
