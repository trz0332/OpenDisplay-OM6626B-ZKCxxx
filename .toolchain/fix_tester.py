import pathlib, re, shutil
base = pathlib.Path(r"D:/Seafile/OM6626B")
src_html = base/"OpenDisplay BLE Tester.html"
src_dir = base/"OpenDisplay BLE Tester_files"
out_dir = base/"toolbox"/"tester_files"
out_html = base/"toolbox"/"tester.html"

if out_dir.exists(): shutil.rmtree(out_dir)
out_dir.mkdir(parents=True)
mapping = {}
for f in src_dir.iterdir():
    if f.is_file():
        new = f.name[:-len(".下载")] if f.name.endswith(".下载") else f.name
        mapping[f.name] = new
        shutil.copy2(f, out_dir/new)
print("files:", len(mapping))

h = src_html.read_text(encoding="utf-8")
h = h.replace("OpenDisplay BLE Tester_files/", "tester_files/")
for old, new in mapping.items():
    h = h.replace(old, new)
# any leftover .下载 references
left = re.findall(r"[A-Za-z0-9_./ -]+\.下载", h)
print("leftover .下载 in html:", len(left))
out_html.write_text(h, encoding="utf-8")

# patch references inside JS files too
for f in out_dir.iterdir():
    if f.suffix in (".js", ".css"):
        t = f.read_text(encoding="utf-8", errors="ignore")
        t2 = t
        for old, new in mapping.items():
            t2 = t2.replace(old, new)
        if t2 != t:
            f.write_text(t2, encoding="utf-8")
            print("patched", f.name)
print("done:", out_html)
