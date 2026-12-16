import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_移植总结.md")
t=p.read_text(encoding="utf-8")
section='''
### 14.9 版本基线

| 版本 | 位置 | 说明 |
|---|---|---|
| **V14** | `backup\\variants\\v14`（含 `src/`、`v14.patch`、README） | **稳定基线**：日历/图片/对时/电压/BLE 正常，上传不断连；断电不保留图片 |
| V15 | 进行中 | 后续所有改动记为 V15，基于 V14 |

**回退**：

```bat
D:\\Seafile\\OM6626B\\flash_clock.cmd "D:\\Seafile\\OM6626B\\backup\\variants\\v14"
```
'''
if "### 14.9 版本基线" not in t:
    t=t.rstrip()+"\n"+section
p.write_text(t,encoding="utf-8")
print("doc updated, lines", len(t.splitlines()))
