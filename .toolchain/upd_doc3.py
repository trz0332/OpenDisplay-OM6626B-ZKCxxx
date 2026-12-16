import pathlib,re
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_移植总结.md")
t=p.read_text(encoding="utf-8")
new='''### 9.3 刷机（一键脚本，推荐）

所有固件共用同一个脚本，只是镜像目录不同：

```bat
:: 刷 OpenDisplay 移植固件（v0.1.13，验证屏幕/传图用）
D:\\Seafile\\OM6626B\\flash_clock.cmd "D:\\Seafile\\OM6626B\\backup\\variants\\122x250_v13"

:: 刷 ZKC21B 时钟固件（中文界面 / 农历 / 节气 / BLE 对时）
D:\\Seafile\\OM6626B\\flash_clock.cmd
```

脚本流程：结束残留 openocd → 启动监听（cmsisdap + 免型号检查的 `apply-profile-zkc21b.tcl`）→
等待 `OM26_READY` → `flash_win.py --write`（`OD_SKIP_BACKUP=2`）→ 复位目标 → 关闭 openocd；
失败自动重试 5 次。

**怎么确认刷进去的是哪个固件**

| 固件 | 镜像目录 | 广播服务 UUID | 开机画面 |
|---|---|---|---|
| OpenDisplay 移植固件 | `backup\\variants\\122x250_v13` | **`0x2446`**（OpenDisplay 私有服务） | `ZKC21B 122x250` + 版本号 `FW 0.1.13` |
| ZKC21B 时钟固件 | `ZKC21B_Clock\\targets\\om6626\\build\\i2c0` | **`0x1805`**（标准 CTS 时间服务） | 中文：`--:--` / `农历…` |

电脑上直接扫一下就能判断：

```python
# 打印 ODC7F607 广播里的服务 UUID：2446 = 移植固件，1805 = 时钟固件
python -c "import asyncio;from bleak import BleakScanner;print(asyncio.run(BleakScanner.discover(timeout=8,return_adv=True)))"
```

> 旧文档里“两个终端分别执行 openocd / flash_win.py”的写法容易失败：
> PowerShell 中 `-c "bindto 127.0.0.1"` 这类带空格参数经 `Start-Process` 传递会被拆开（OpenOCD 报
> `Unexpected command line argument: 127.0.0.1` 后退出，随后 `flash_win.py` 报 `WinError 10061`），
> 多行反引号复制到终端也常被换行破坏。现在统一用 `flash_clock.cmd`。

手动方式（了解原理时用）：

```bat
taskkill /IM openocd.exe /F
start "om26" /min openocd -f "D:\\Seafile\\OM6626B\\OpenDisplay-OM6626B\\tools\\openocd\\cmsisdap.cfg" ^
  -f "D:\\Seafile\\OM6626B\\OpenDisplay-OM6626B\\tools\\openocd\\hold.tcl" ^
  -f "D:\\Seafile\\OM6626B\\OpenDisplay-OM6626B\\tools\\openocd\\om26-debug-profile.tcl" ^
  -c "bindto 127.0.0.1" -c "tcl port 6666" -c "telnet port disabled" -c "gdb port disabled" ^
  -c "set om26_uart keep" -c "adapter speed 1000" -c "init" ^
  -f "D:\\Seafile\\OM6626B\\.toolchain\\apply-profile-zkc21b.tcl"
ping -n 9 127.0.0.1 >nul
set OD_SKIP_BACKUP=2
python "D:\\Seafile\\OM6626B\\flash_win.py" --image-dir "D:\\Seafile\\OM6626B\\backup\\variants\\122x250_v13" --write
python "D:\\Seafile\\OM6626B\\.toolchain\\reset_target.py"
```

'''
t2=re.sub(r"### 9\.3 刷机（一键脚本，推荐）.*?(?=### 9\.4)", lambda m: new, t, count=1, flags=re.S)
if t2==t:
    t2=re.sub(r"### 9\.3 刷机.*?(?=### 9\.4)", lambda m: new, t, count=1, flags=re.S)
assert t2!=t, "no substitution"
p.write_text(t2,encoding="utf-8")
print("doc updated")
