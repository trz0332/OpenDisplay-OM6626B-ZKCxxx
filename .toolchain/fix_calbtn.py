import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")
t=t.replace("$('btnCal').addEventListener('click', () => { syncTime(); setMode(1); });",
            "$('btnCal').addEventListener('click', async () => { await syncTime(); await setMode(1); });")
p.write_text(t,encoding="utf-8")
print("await added")
