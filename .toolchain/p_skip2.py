import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/tools/flash.py")
t=p.read_text(encoding="utf-8")
# 1) save_backup: mode 2 -> 不读旧固件
t=t.replace("""    ocd.call("poll off")
    old_app = ocd.dump(directory / "before-app.bin", BASE + APP, total)""",
"""    ocd.call("poll off")
    if os.environ.get("OD_SKIP_BACKUP") == "2":
        print("OD_SKIP_BACKUP=2: writing every non-0xFF sector without reading the old app",
              flush=True)
        return b"\\xff" * total, None
    old_app = ocd.dump(directory / "before-app.bin", BASE + APP, total)""")
# 2) write_image: mode 2 -> 跳过 first_word 校验与最终回读
t=t.replace("""    jedec, first_word, sr1 = ocd.run(1)
    if jedec >> 16 != 0x14 or first_word != struct.unpack_from("<I", old_app)[0] or sr1 & 1:
        raise RuntimeError("JEDEC capacity, flash vector or status mismatch")""",
"""    jedec, first_word, sr1 = ocd.run(1)
    if jedec >> 16 != 0x14:
        raise RuntimeError("JEDEC capacity mismatch")
    if old_boot is not None and (first_word != struct.unpack_from("<I", old_app)[0] or sr1 & 1):
        raise RuntimeError("flash vector or status mismatch")""")
t=t.replace("""    if ocd.dump(directory / "after-app.bin", BASE + APP, total) != expanded:
        raise RuntimeError("Full application readback mismatch")
    if ocd.dump(directory / "after-boot.bin", BASE, APP) != old_boot:
        raise RuntimeError("Boot or CPFT area differs")""",
"""    if old_boot is None:
        print("write complete (readback verification skipped)", flush=True)
        return
    if ocd.dump(directory / "after-app.bin", BASE + APP, total) != expanded:
        raise RuntimeError("Full application readback mismatch")
    if ocd.dump(directory / "after-boot.bin", BASE, APP) != old_boot:
        raise RuntimeError("Boot or CPFT area differs")""")
p.write_text(t,encoding="utf-8")
print("flash.py patched for OD_SKIP_BACKUP=2")
