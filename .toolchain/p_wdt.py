import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/tools/flash.py")
t=p.read_text(encoding="utf-8")
t=t.replace("""        # Re-assert halt so core register access is guaranteed after load_image.
        self.call("halt")""","""        # Re-assert halt so core register access is guaranteed after load_image.
        self.call("halt")
        # Re-arm the watchdog pause before every sector: the pause window expires
        # while the RAM loader runs, and an expiring watchdog resets the chip
        # mid-flash (symptom: failed to read memory at 0x2001xxxx).
        try:
            self.call("om26_profile_wdt_key 0x6666")
        except RuntimeError:
            pass""")
p.write_text(t,encoding="utf-8")
print("wdt refresh added")
