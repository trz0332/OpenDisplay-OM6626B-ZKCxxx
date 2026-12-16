import pathlib,re
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/README.md")
t=p.read_text(encoding="utf-8")
new="""## 1. 当前进度

| 功能 | 状态 |
|---|---|
| 时间/日期/星期显示 | ✅ 已实现 |
| 每分钟自动刷新（全屏 4 色刷新） | ✅ 已实现 |
| **农历显示（1900–2099，含闰月）** | ✅ 已实现 |
| **二十四节气（2000–2099，当天显示）** | ✅ 已实现 |
| BLE 对时（标准 Current Time Service 0x1805 / 0x2A2B） | ✅ 已实现（待实测） |
| 设备名 `OD` + MAC 后 6 位，放主广播包 | ✅ 已实现 |
| 电量显示 | ⚠️ 固定 100%（板上电池分压未确认） |
| 节假日 | ⏳ 待实现（需年度公告表） |
| 时间校准（晶振微调） | ⏳ 未实现 |
| BLE OTA | ⏳ 未实现 |
| 中文界面（农历/节气汉字） | ⏳ 需 CJK 字库（当前用 ASCII：`L10-29`、`DAXUE`） |

"""
t=re.sub(r"## 1\. 当前进度.*?\n---\n", new+"---\n", t, count=1, flags=re.S)
p.write_text(t,encoding="utf-8")
print("README progress updated")
