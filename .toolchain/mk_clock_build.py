import pathlib
src=pathlib.Path(r"D:/Seafile/OM6626B/.toolchain/build_win.py").read_text(encoding="utf-8")
src=src.replace('HERE = Path(__file__).resolve().parent          # ...\\OM6626B\\.toolchain',
                'HERE = Path(__file__).resolve().parent          # ...\\ZKC21B_Clock')
src=src.replace('BASE = HERE.parent                              # ...\\OM6626B',
                'BASE = HERE.parent                              # ...\\OM6626B')
src=src.replace('REPO = BASE / "OpenDisplay-OM6626B"','REPO = HERE')
src=src.replace('SDK_ROOT = DEPS / "freeink/sdk"','SDK_ROOT = Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/.deps/freeink/sdk")')
src=src.replace('UZLIB_ROOT = DEPS / "uzlib"','UZLIB_ROOT = Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/.deps/uzlib")')
src=src.replace('QRCODE_ROOT = DEPS / "qrcode"','QRCODE_ROOT = Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/.deps/qrcode")')
src=src.replace('TOOLCHAIN_NAME = "xpack-arm-none-eabi-gcc-12.3.1-1.2"','TOOLCHAIN_NAME = "xpack-arm-none-eabi-gcc-12.3.1-1.2"')
pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/build_clock.py").write_text(src,encoding="utf-8")
print("build_clock.py written")
