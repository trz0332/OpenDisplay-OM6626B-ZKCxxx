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

HERE = Path(__file__).resolve().parent          # repo\.toolchain
BASE = HERE.parent                              # repo root
# Works in both layouts:
#   * GitHub repo root: targets/ next to .toolchain/
#   * original workspace: .toolchain/ next to OpenDisplay-OM6626B/
REPO = BASE / "OpenDisplay-OM6626B"
if not (REPO / "targets").is_dir():
    REPO = BASE
PORT = REPO / "targets/om6626"  # 默认值，--port 会覆盖
DEPS = PORT / ".deps"
SDK_ROOT = DEPS / "freeink/sdk"
UZLIB_ROOT = DEPS / "uzlib"
QRCODE_ROOT = DEPS / "qrcode"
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
    "hal/driver/include", "hal/driver/common", "hal/driver/om6626", "hal/device/include",
    "components/shell", "components/eeprom", "components/ble/include",
    "components/ble/controller/include", "components/ble/host/include",
    "components/ble/mesh/include", "components/nvds", "components/evt",
    "components/crypto", "components/crypto/micro_ecc", "components/pm",
    "components/mbr", "components/trace",
]

# 两块板共用的源文件
APP_C_COMMON = ["src/main.c", "src/ble.c", "src/board.c", "src/led.c",
                "src/protocol.c", "src/calendar.c", "src/cal_page.c",
                "src/batt.c", "src/ota.c"]

# OTA bootloader source (its own link at OTA_BOOT_BASE)
BOOT_C = ["src/ota_boot.c"]

# OTA flash layout (keep in sync with targets/om6626/src/ota_layout.h)
BOOT_BASE = 0x00404000
BOOT_SIZE = 0x00010000
APP_BASE = BOOT_BASE + BOOT_SIZE
APP_END = 0x00452000
APP_SIZE = APP_END - APP_BASE

# 板级专用文件：显示驱动、启动页、日历排版（--board 选择）
APP_C_BOARD = {
    "21": ["src/panel_21.c", "src/boot_21.c", "src/cal_21.c"],
    "42": ["src/panel_42.c", "src/boot_42.c", "src/cal_42.c"],
}

CPU = ["-mthumb", "-mcpu=cortex-m4"]
CFLAGS = CPU + [
    "-std=gnu99", "-Os", "-g", "-fdata-sections", "-ffunction-sections",
    "-fno-delete-null-pointer-checks", "-Wall", "-Wextra",
]


def fwd(path):
    return str(path).replace("\\", "/")


def run(cmd, cwd=None):
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode != 0:
        sys.stderr.write(result.stdout or "")
        sys.stderr.write(result.stderr or "")
        raise SystemExit(f"command failed ({result.returncode}): {' '.join(cmd)}")
    return result.stdout


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def intel_hex(data, base):
    """Intel HEX for a raw image at absolute address base (type 04 + 00)."""
    lines = []
    upper = None
    pos = 0
    while pos < len(data):
        addr = base + pos
        hi = (addr >> 16) & 0xFFFF
        if hi != upper:
            rec = [0x02, 0x00, 0x00, 0x04, (hi >> 8) & 0xFF, hi & 0xFF]
            rec.append((-sum(rec)) & 0xFF)
            lines.append(":" + "".join(f"{b:02X}" for b in rec))
            upper = hi
        chunk = min(32, len(data) - pos, 0x10000 - (addr & 0xFFFF))
        rec = [chunk, (addr >> 8) & 0xFF, addr & 0xFF, 0x00]
        rec += list(data[pos:pos + chunk])
        rec.append((-sum(rec)) & 0xFF)
        lines.append(":" + "".join(f"{b:02X}" for b in rec))
        pos += chunk
    lines.append(":00000001FF")
    return "\n".join(lines) + "\n"


def build_sha(app_c, i2c, board="21"):
    group = list(app_c) + list(BOOT_C)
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
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--i2c", type=int, choices=(0, 1), default=0)
    ap.add_argument("--port", default="om6626", help="targets/<name>，默认 om6626（2.13\\\"）")
    ap.add_argument("--board", default="21", choices=["21", "42"],
                    help="21 = ZKC21B-NE4（2.13 寸），42 = ZKC42B-NE4（4.2 寸）")
    ap.add_argument("--pm", type=int, choices=(0, 1, 2, 3, 4, 5, 6), default=0,
                    help="1 = 空闲进 retention sleep（省电实验）")
    ap.add_argument("--jobs", type=int, default=min(16, (os.cpu_count() or 4)))
    args = ap.parse_args()
    if args.port.endswith("_42"):
        args.board = "42"

    global PORT, DEPS, SDK_ROOT, UZLIB_ROOT, QRCODE_ROOT, ROMLIB, ZLIB
    if args.port != "om6626":
        PORT = REPO / f"targets/{args.port}"
        DEPS = PORT / ".deps"
        SDK_ROOT = DEPS / "freeink/sdk"
        UZLIB_ROOT = DEPS / "uzlib"
        QRCODE_ROOT = DEPS / "qrcode"
        ROMLIB = SDK_ROOT / "hal/device/om6626/rom_lib/current/GCC"
        ZLIB = UZLIB_ROOT / "src"

    if not (DEPS / "freeink" / "sdk").is_dir():
        print("SDK/uzlib/qrcode missing; running .toolchain/fetch_deps.py ...")
        fetch = subprocess.run([sys.executable, str(HERE / "fetch_deps.py")], cwd=str(REPO))
        if fetch.returncode != 0:
            raise SystemExit("dependency fetch failed")

    cc = fwd(TOOLCHAIN / f"bin/{CROSS}gcc.exe")
    if not Path(cc).is_file():
        raise SystemExit(
            f"toolchain not found: {cc}\n"
            "Run: python .toolchain/fetch_toolchain.py\n"
            "or set ARM_GCC_TOOLCHAIN to the xpack-arm-none-eabi-gcc-12.3.1-1.2 directory.")
    objcopy = cc.replace("gcc.exe", "objcopy.exe")

    suffix = {0: "", 1: "-pm", 2: "-pm2", 3: "-pm3-duty", 4: "-pm4-diag", 5: "-pm5-chk", 6: "-pm6-adv10s"}[args.pm]
    build_dir = PORT / f"build/board{args.board}/i2c{args.i2c}{suffix}"
    out = build_dir / "opendisplay-zkc21b-nae4"
    build_dir.mkdir(parents=True, exist_ok=True)

    app_c = list(APP_C_COMMON) + list(APP_C_BOARD[args.board])
    if args.i2c:
        app_c.append("src/nfc.c")

    project_includes = [f"-I{fwd(REPO / 'include')}", f"-I{fwd(ZLIB)}",
                        f"-I{fwd(QRCODE_ROOT)}", f"-I{fwd(PORT / 'src')}"]
    sdk_includes = [f"-I{fwd(SDK_ROOT / p)}" for p in SDK_INCLUDES]
    prefix_maps = [f"-fmacro-prefix-map={fwd(SDK_ROOT)}=sdk",
                   f"-fmacro-prefix-map={fwd(UZLIB_ROOT)}=uzlib"]
    defines = ["-DCONFIG_OM6626A=1", "-DCONFIG_LIB_PRESET_BLE_1PERIPHERAL",
               "-DCONFIG_AUTOCONF_PRESET", "-D_start=main",
               f"-DOD_ENABLE_I2C={args.i2c}"]
    if args.board == "42":
        defines.append("-DOD_BOARD_42=1")
    if args.pm:
        defines.append("-DOD_PM_SLEEP=1")
    if args.pm == 2:
        defines.append("-DOD_PM_STOP_ADV=1")
    if args.pm == 3:
        defines.append("-DOD_PM_DUTY=1")
    if args.pm >= 4:
        defines.append("-DOD_PM_DIAG=1")
    if args.pm == 6:
        defines.append("-DOD_ADV_INTV_UNITS=16000")
    cppflags = project_includes + sdk_includes + defines + prefix_maps
    bsha = build_sha(app_c, args.i2c, args.board)

    jobs = []
    app_objs = []
    boot_objs = []
    for rel in app_c:
        obj = build_dir / Path(rel).with_suffix(".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append(([cc] + cppflags + CFLAGS + [f"-DOD_BUILD_SHA=\"{bsha}\"", "-Werror",
                                                "-c", fwd(PORT / rel), "-o", fwd(obj)], obj))
        app_objs.append(obj)
    for rel in SDK_C:
        obj = build_dir / "sdk" / Path(rel).with_suffix(".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append(([cc] + cppflags + CFLAGS + ["-w", "-c", fwd(SDK_ROOT / rel),
                                                "-o", fwd(obj)], obj))
        app_objs.append(obj)
        boot_objs.append(obj)
    for rel in SDK_ASM:
        obj = build_dir / "sdk" / Path(rel).with_suffix(".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append(([cc] + cppflags + CPU + ["-c", fwd(SDK_ROOT / rel),
                                             "-o", fwd(obj)], obj))
        app_objs.append(obj)
        boot_objs.append(obj)
    for src in (ZLIB / "adler32.c", ZLIB / "od_zlib_stream.c"):
        obj = build_dir / "zip" / f"{src.stem}.o"
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append(([cc] + project_includes + CFLAGS + ["-c", fwd(src), "-o", fwd(obj)], obj))
        app_objs.append(obj)
    qr_obj = build_dir / "qr/qrcode.o"
    qr_obj.parent.mkdir(parents=True, exist_ok=True)
    jobs.append(([cc] + project_includes + CFLAGS + ["-c", fwd(QRCODE_ROOT / "qrcode.c"),
                                                    "-o", fwd(qr_obj)], qr_obj))
    app_objs.append(qr_obj)
    for rel in BOOT_C:
        obj = build_dir / "boot" / Path(rel).with_suffix(".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append(([cc] + cppflags + CFLAGS + [f"-DOD_BUILD_SHA=\"{bsha}\"", "-Werror",
                                                "-c", fwd(PORT / rel), "-o", fwd(obj)], obj))
        boot_objs.append(obj)

    print(f"build SHA {bsha}; compiling {len(jobs)} objects with {args.jobs} jobs")
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(run, cmd) for cmd, _ in jobs]
        for i, future in enumerate(concurrent.futures.as_completed(futures), 1):
            future.result()
            if i % 10 == 0 or i == len(futures):
                print(f"  compiled {i}/{len(futures)}")

    # Linker scripts: app at OTA_APP_BASE, bootloader at OTA_BOOT_BASE.
    source = (ROMLIB / "linker_flash.ld").read_text()

    def derive(origin, length_k):
        text = source.replace("ORIGIN = 0x00404000, LENGTH = 1012K",
                              f"ORIGIN = 0x{origin:08x}, LENGTH = {length_k}K")
        text = text.replace("__STACK_SIZE = 0x800;", "__STACK_SIZE = 0x1000;")
        if f"ORIGIN = 0x{origin:08x}, LENGTH = {length_k}K" not in text:
            raise SystemExit("unexpected linker_flash.ld; cannot derive linker scripts")
        return text

    app_linker = build_dir / "linker.ld"
    app_linker.write_text(derive(APP_BASE, APP_SIZE // 1024))
    boot_linker = build_dir / "linker-boot.ld"
    boot_linker.write_text(derive(BOOT_BASE, BOOT_SIZE // 1024))

    app_out = build_dir / "opendisplay-zkc21b-nae4.ota"
    boot_out = build_dir / "ota-boot"

    def link_image(objs, linker, output):
        link = ([cc] + CPU + ["-nostartfiles", "-static", "-N", f"-T{fwd(linker)}",
                              f"-L{fwd(ROMLIB)}",
                              f"-Wl,--gc-sections,-Map={fwd(output)}.map,--print-memory-usage"]
                + [fwd(o) for o in objs]
                + ["--specs=nano.specs", "-lc", "-lnosys", "-lm",
                   fwd(ROMLIB / "rom_lib_ble_1peripheral.a"), "-o", fwd(output) + ".elf"])
        print(f"linking {output.name}")
        print(run(link).strip())
        run([objcopy, "-O", "binary", fwd(output) + ".elf", fwd(output) + ".bin"])
        run([objcopy, "-O", "ihex", fwd(output) + ".elf", fwd(output) + ".hex"])

    link_image(app_objs, app_linker, app_out)
    link_image(boot_objs, boot_linker, boot_out)

    app_bin = Path(str(app_out) + ".bin").read_bytes()
    boot_bin = Path(str(boot_out) + ".bin").read_bytes()
    if len(app_bin) > APP_SIZE:
        raise SystemExit(f"application image is {len(app_bin)} bytes, slot is {APP_SIZE}")
    if len(boot_bin) > BOOT_SIZE:
        raise SystemExit(f"bootloader image is {len(boot_bin)} bytes, slot is {BOOT_SIZE}")

    # The SWD flasher still writes one image at 0x404000: bootloader + padding + app.
    combined = boot_bin + b"\xff" * (BOOT_SIZE - len(boot_bin)) + app_bin
    Path(str(out) + ".bin").write_bytes(combined)
    Path(str(out) + ".hex").write_text(intel_hex(combined, BOOT_BASE), encoding="ascii")
    # Old builds left a combined .elf/.map linked for the pre-OTA layout.
    for stale in (Path(str(out) + ".elf"), Path(str(out) + ".map")):
        if stale.exists():
            stale.unlink()

    # The OTA image is the raw application linked at OTA_APP_BASE.
    sp = int.from_bytes(app_bin[0:4], "little")
    reset = int.from_bytes(app_bin[4:8], "little")
    if (sp & 7) or not 0x20000000 < sp <= 0x20014000:
        raise SystemExit(f"application stack pointer looks wrong: {sp:#010x}")
    if not (reset & 1) or not (APP_BASE <= reset - 1 < APP_BASE + len(app_bin)):
        raise SystemExit(f"application reset vector looks wrong: {reset:#010x}")
    (build_dir / "ota.sha256").write_text(
        f"{sha256(app_bin)}  {app_out.name}.bin\n", encoding="ascii")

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
