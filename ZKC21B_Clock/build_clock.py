#!/usr/bin/env python3
"""Build OpenDisplay-OM6626B on Windows without make/sh.

Mirrors the rules in the repository Makefiles:
  * compile the OnMicro SDK, uzlib, qrcode and the application sources
  * derive the 324K linker script from the SDK's linker_flash.ld
  * link, produce BIN/HEX, build the SRAM flasher, write SHA256SUMS
  * finally run tools/image_bundle.py for verification

Usage:
    python build_win.py            # I2C=0
    python build_win.py --i2c 1    # I2C=1 (NFC)
"""

import argparse
import concurrent.futures
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # ...\ZKC21B_Clock
BASE = HERE.parent                              # ...\OM6626B
REPO = HERE
PORT = REPO / "targets/om6626"
DEPS = PORT / ".deps"
SDK_ROOT = Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/.deps/freeink/sdk")
UZLIB_ROOT = Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/.deps/uzlib")
QRCODE_ROOT = Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/.deps/qrcode")
ROMLIB = SDK_ROOT / "hal/device/om6626/rom_lib/current/GCC"
ZLIB = UZLIB_ROOT / "src"

TOOLCHAIN_NAME = "xpack-arm-none-eabi-gcc-12.3.1-1.2"
TOOLCHAIN = next(
    (p for p in (
        Path(os.environ.get("ARM_GCC_TOOLCHAIN", "")) if os.environ.get("ARM_GCC_TOOLCHAIN") else None,
        Path("D:/Tools") / TOOLCHAIN_NAME,
        HERE / TOOLCHAIN_NAME,
    ) if p and (p / "bin" / "arm-none-eabi-gcc.exe").is_file()),
    Path("D:/Tools") / TOOLCHAIN_NAME,
)
CROSS = "arm-none-eabi-"

SDK_C = [
    "common/om_libc_retarget.c", "common/om_printf.c", "common/om_fifo.c",
    "common/om_list.c", "common/om_utils.c", "common/om_log.c",
    "components/shell/shell.c", "components/shell/shell_cmd.c",
    "components/shell/shell_port.c", "components/ble/common/ob_mem_heap.c",
    "components/evt/evt.c", "components/evt/evt_timer.c",
    "components/crypto/sha256.c", "components/crypto/micro_ecc/uECC.c",
    "components/pm/pm.c", "components/mbr/mbr.c", "components/trace/trc_io.c",
    "hal/driver/common/drv_isr.c", "hal/driver/common/drv_usart.c",
    "hal/driver/common/drv_usart_ex.c", "hal/driver/common/drv_wdt.c",
    "hal/driver/common/drv_pmu_timer.c", "hal/driver/common/drv_cortex.c",
    "hal/driver/common/drv_24g.c", "hal/driver/common/drv_aes_hw.c",
    "hal/driver/common/drv_gpio.c", "hal/driver/common/drv_efuse.c",
    "hal/driver/common/drv_sf_base.c", "hal/driver/common/drv_sf_sys.c",
    "hal/driver/common/drv_sf.c", "hal/driver/common/drv_dma.c",
    "hal/driver/common/drv_spi.c", "hal/driver/common/drv_i2c.c",
    "hal/driver/common/drv_rtc.c", "hal/driver/common/drv_radio.c",
    "hal/driver/common/drv_tim.c", "hal/driver/common/drv_lp_tim.c",
    "hal/driver/common/drv_rng.c",
    "hal/driver/om6626/drv_pinmux.c", "hal/driver/om6626/drv_pmu.c",
    "hal/driver/om6626/drv_rcc.c", "hal/driver/om6626/drv_calib.c",
    "hal/driver/om6626/drv_calib_repair.c", "hal/driver/om6626/drv_adc.c",
    "hal/device/om6626/system.c",
]

SDK_ASM = ["hal/device/om6626/GCC/system_asm.S", "hal/device/om6626/GCC/startup.S"]

SDK_INCLUDES = [
    "bsp/include", "common", "include", "hal/CMSIS/Core/Include",
    "hal/driver/include", "hal/driver/om6626", "hal/device/include",
    "components/shell", "components/eeprom", "components/ble/include",
    "components/ble/controller/include", "components/ble/host/include",
    "components/ble/mesh/include", "components/nvds", "components/evt",
    "components/crypto", "components/crypto/micro_ecc", "components/pm",
    "components/mbr", "components/trace",
]

APP_C = ["src/main.c", "src/ble.c", "src/board.c", "src/led.c",
         "src/panel.c", "src/clock.c", "src/calendar.c"]

CPU = ["-mthumb", "-mcpu=cortex-m4"]
CFLAGS = CPU + [
    "-std=gnu99", "-Os", "-g", "-fdata-sections", "-ffunction-sections",
    "-fno-delete-null-pointer-checks", "-Wall", "-Wextra",
]


def fwd(path):
    return str(path).replace("\\", "/")


def run(cmd, cwd=None):
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        sys.stderr.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise SystemExit(f"command failed ({result.returncode}): {' '.join(cmd)}")
    return result.stdout


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def build_sha(app_c, i2c):
    group = list(app_c)
    group += [fwd(os.path.relpath(p, PORT)) for p in (PORT / "src").glob("*.h")]
    group += [fwd(os.path.relpath(p, PORT)) for p in (REPO / "include").glob("opendisplay_*.h")]
    group.sort()
    ordered = [PORT / p for p in group]
    ordered += [ZLIB / "adler32.c", ZLIB / "od_zlib_stream.c",
                QRCODE_ROOT / "qrcode.c", QRCODE_ROOT / "qrcode.h"]
    digest = hashlib.sha256()
    for path in ordered:
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--i2c", type=int, choices=(0, 1), default=0)
    ap.add_argument("--jobs", type=int, default=min(16, (os.cpu_count() or 4)))
    args = ap.parse_args()

    cc = fwd(TOOLCHAIN / f"bin/{CROSS}gcc.exe")
    if not Path(cc).is_file():
        raise SystemExit(
            f"toolchain not found: {cc}\n"
            "Set ARM_GCC_TOOLCHAIN to the xpack-arm-none-eabi-gcc-12.3.1-1.2 directory.")
    objcopy = cc.replace("gcc.exe", "objcopy.exe")

    build_dir = PORT / f"build/i2c{args.i2c}"
    out = build_dir / "opendisplay-zkc26b-nae4"
    build_dir.mkdir(parents=True, exist_ok=True)

    app_c = list(APP_C)


    project_includes = [f"-I{fwd(REPO / 'include')}", f"-I{fwd(ZLIB)}",
                        f"-I{fwd(QRCODE_ROOT)}", f"-I{fwd(PORT / 'src')}"]
    sdk_includes = [f"-I{fwd(SDK_ROOT / p)}" for p in SDK_INCLUDES]
    prefix_maps = [f"-fmacro-prefix-map={fwd(SDK_ROOT)}=sdk",
                   f"-fmacro-prefix-map={fwd(UZLIB_ROOT)}=uzlib"]
    defines = ["-DCONFIG_OM6626A=1", "-DCONFIG_LIB_PRESET_BLE_1PERIPHERAL",
               "-DCONFIG_AUTOCONF_PRESET", "-D_start=main",
               f"-DOD_ENABLE_I2C={args.i2c}"]
    cppflags = project_includes + sdk_includes + defines + prefix_maps
    bsha = build_sha(app_c, args.i2c)

    jobs = []
    for rel in app_c:
        obj = build_dir / Path(rel).with_suffix(".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append(([cc] + cppflags + CFLAGS + [f"-DOD_BUILD_SHA=\"{bsha}\"", "-Werror",
                                                "-c", fwd(PORT / rel), "-o", fwd(obj)], obj))
    for rel in SDK_C:
        obj = build_dir / "sdk" / Path(rel).with_suffix(".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append(([cc] + cppflags + CFLAGS + ["-w", "-c", fwd(SDK_ROOT / rel),
                                                "-o", fwd(obj)], obj))
    for rel in SDK_ASM:
        obj = build_dir / "sdk" / Path(rel).with_suffix(".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append(([cc] + cppflags + CPU + ["-c", fwd(SDK_ROOT / rel),
                                             "-o", fwd(obj)], obj))
    for src in (ZLIB / "adler32.c", ZLIB / "od_zlib_stream.c"):
        obj = build_dir / "zip" / f"{src.stem}.o"
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append(([cc] + project_includes + CFLAGS + ["-c", fwd(src), "-o", fwd(obj)], obj))
    qr_obj = build_dir / "qr/qrcode.o"
    qr_obj.parent.mkdir(parents=True, exist_ok=True)
    jobs.append(([cc] + project_includes + CFLAGS + ["-c", fwd(QRCODE_ROOT / "qrcode.c"),
                                                    "-o", fwd(qr_obj)], qr_obj))

    print(f"build SHA {bsha}; compiling {len(jobs)} objects with {args.jobs} jobs")
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(run, cmd) for cmd, _ in jobs]
        for i, future in enumerate(concurrent.futures.as_completed(futures), 1):
            future.result()
            if i % 10 == 0 or i == len(futures):
                print(f"  compiled {i}/{len(futures)}")

    # Linker script derived from the SDK one, exactly like the Makefile.
    linker = build_dir / "linker.ld"
    source = (ROMLIB / "linker_flash.ld").read_text()
    source = source.replace("LENGTH = 1012K", "LENGTH = 324K")
    source = source.replace("__STACK_SIZE = 0x800;", "__STACK_SIZE = 0x1000;")
    linker.write_text(source)
    if "ORIGIN = 0x00404000, LENGTH = 324K" not in source:
        raise SystemExit("unexpected linker_flash.ld; cannot derive linker.ld")

    objects = [obj for _, obj in jobs]
    link = ([cc] + CPU + ["-nostartfiles", "-static", "-N", f"-T{fwd(linker)}",
                          f"-L{fwd(ROMLIB)}",
                          f"-Wl,--gc-sections,-Map={fwd(out)}.map,--print-memory-usage"]
            + [fwd(o) for o in objects]
            + ["--specs=nano.specs", "-lc", "-lnosys", "-lm",
               fwd(ROMLIB / "rom_lib_ble_1peripheral.a"), "-o", fwd(out) + ".elf"])
    print("linking")
    print(run(link).strip())

    run([objcopy, "-O", "binary", fwd(out) + ".elf", fwd(out) + ".bin"])
    run([objcopy, "-O", "ihex", fwd(out) + ".elf", fwd(out) + ".hex"])

    # SRAM flasher (tools/ram-flash.c) linked for 0x2000f000.
    ram_elf = build_dir / "ram-flash.elf"
    ram_bin = build_dir / "ram-flash.bin"
    run([cc] + CPU + ["-Os", "-ffreestanding", "-fno-builtin",
                      "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
                      "-nostdlib", "-Wl,--section-start=.entry=0x2000f000,"
                      "-Ttext=0x2000f200,--entry=run",
                      fwd(REPO / "tools/ram-flash.c"), "-o", fwd(ram_elf)])
    run([objcopy, "-O", "binary", fwd(ram_elf), fwd(ram_bin)])

    sums = []
    for name in (out.name + ".bin", out.name + ".hex", "ram-flash.bin"):
        data = (build_dir / name).read_bytes()
        sums.append(f"{sha256(data)}  {name}")
    (build_dir / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="ascii")

    print(run([sys.executable, fwd(REPO / "tools/image_bundle.py"), fwd(build_dir)]).strip())
    sizes = {p.name: p.stat().st_size for p in build_dir.iterdir() if p.is_file()}
    print("artifacts:")
    for name in sorted(sizes):
        print(f"  {name:40s} {sizes[name]:>8d} bytes")
    print(f"done: {build_dir}")


if __name__ == "__main__":
    main()
