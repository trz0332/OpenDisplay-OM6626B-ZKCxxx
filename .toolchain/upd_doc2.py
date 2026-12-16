import pathlib,re
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_移植总结.md")
t=p.read_text(encoding="utf-8")
new='''### 9.3 刷机（一键脚本，推荐）

```bat
D:\\Seafile\\OM6626B\\flash_clock.cmd
```

它做的事：结束残留 openocd → 启动监听（cmsisdap + 免型号检查的 profile）→ 等待 `OM26_READY` →
`flash_win.py --write` 写入 → 复位目标 → 关闭 openocd。失败会自动重试 5 次。

刷别的镜像（例如出厂还原包）：

```bat
flash_clock.cmd "D:\\Seafile\\OM6626B\\backup\\variants\\factory_restore"
```

> 旧文档里“两个终端分别执行 openocd / flash_win.py”的写法容易失败：
> PowerShell 中 `-c "bindto 127.0.0.1"` 这类带空格参数经 `Start-Process` 传递会被拆开，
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
python "D:\\Seafile\\OM6626B\\flash_win.py" --image-dir "D:\\Seafile\\OM6626B\\ZKC21B_Clock\\targets\\om6626\\build\\i2c0" --write
python "D:\\Seafile\\OM6626B\\.toolchain\\reset_target.py"
```

'''
t2=re.sub(r"### 9\.3 刷机命令.*?(?=### 9\.4)", lambda m: new, t, count=1, flags=re.S)
assert t2!=t, "no substitution"
p.write_text(t2,encoding="utf-8")
print("updated")
