import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/flash_clock.ps1")
t=p.read_text(encoding="utf-8")
t=t.replace("""    Start-Process -FilePath "openocd" -ArgumentList $openocdArgs -WorkingDirectory $repo `
        -RedirectStandardOutput $log -RedirectStandardError $err -WindowStyle Hidden | Out-Null""",
"""    $line = ($openocdArgs | ForEach-Object { if ($_ -match '\\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
    Start-Process -FilePath "openocd" -ArgumentList $line -WorkingDirectory $repo `
        -RedirectStandardOutput $log -RedirectStandardError $err -WindowStyle Hidden | Out-Null""")
p.write_text(t,encoding="utf-8")
print("quoting fixed")
