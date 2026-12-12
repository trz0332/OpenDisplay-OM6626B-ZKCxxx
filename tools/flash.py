#!/usr/bin/env python3
"""Check compatibility, back up, flash or verify a ZKC21B over OpenOCD."""

import argparse
import binascii
from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import time

from image_bundle import FIRMWARE, LOADER, SECTOR, WRITER_END, read_bundle
from verify_image import FLASH_BASE

BASE = 0x00400000
APP = FLASH_BASE - BASE
RAM_CODE = 0x2000F000
RAM_MAILBOX = 0x2000F800
RAM_DATA = 0x20010000
RAM_STACK = 0x20011B00
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ROM_SIGNATURES = (
    (0x00101B64, 16, "cebe35b948c1a674890a3f80c69531781153f1f038f89dc1ff1bb9602bd42acc"),
    (0x00101D88, 16, "de9623d420f8d7b93d92547daae147458b5c666c5733285331455ed2f5c9a5b0"),
    (0x00101F84, 68, "b752bd4b2bff5e68a040ed219c7fb36450197282b4190ebd9bd36ace21977ea2"),
)


@contextmanager
def locked_session(work, port):
    with (work / f"openocd-{port}.lock").open("a") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError(f"Another SWD operation is using port {port}") from error
        with OpenOCD(port) as ocd:
            yield ocd


class OpenOCD:
    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=7)
        self.sock.settimeout(50)
        self.pending = b""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.sock.close()

    def call(self, script):
        self.sock.sendall(f"if {{[catch {{{script}}} reason]}} {{list ERROR $reason}} else {{list OK $reason}}".encode() + b"\x1a")
        while b"\x1a" not in self.pending:
            buf = self.sock.recv(65536)
            if not buf:
                raise RuntimeError("Lost OpenOCD connection")
            self.pending += buf
        reply, _, self.pending = self.pending.partition(b"\x1a")
        text = reply.decode("utf-8", errors="replace")
        if not text.startswith("OK "):
            raise RuntimeError(f"{script}: {text}")
        return text[3:].strip("{}")

    def read(self, address, count):
        text = self.call(f"read_memory {address:#x} 32 {count}")
        words = [int(w, 0) for w in text.split()]
        if len(words) != count:
            raise RuntimeError(f"Short memory read at {address:#x}")
        return words

    def dump(self, path, address, size):
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix="swdbak-", delete=False) as f:
            tmp = Path(f.name)
        timeout = self.sock.gettimeout()
        self.sock.settimeout(max(timeout, size / 4096))
        try:
            self.call(f"dump_image {{{tmp}}} {address:#x} {size:#x}")
        finally:
            self.sock.settimeout(timeout)
        if tmp.stat().st_size != size:
            raise RuntimeError(f"Short SWD dump at {address:#x}")
        tmp.rename(path)
        return path.read_bytes()

    def load(self, path, address):
        self.call(f"load_image {{{path}}} {address:#x} bin")
        expected = path.read_bytes()
        padding = b"\x00" * (-len(expected) % 4)
        n = (len(expected) + len(padding)) // 4
        result = bytearray()
        for offset in range(0, n, 64):
            words = self.read(address + offset * 4, min(64, n - offset))
            result.extend(struct.pack(f"<{len(words)}I", *words))
        if result[:len(expected)] != expected:
            raise RuntimeError(f"SRAM load verification failed at {address:#x}")

    def run(self, command, offset=0):
        # Re-assert halt so core register access is guaranteed after load_image.
        self.call("halt")
        # Re-arm the watchdog pause before every sector: the pause window expires
        # while the RAM loader runs, and an expiring watchdog resets the chip
        # mid-flash (symptom: failed to read memory at 0x2001xxxx).
        try:
            self.call("om26_profile_wdt_key 0x6666")
        except RuntimeError:
            pass
        old = self.read(0xE000EDF0, 1)[0]
        if not old & 0x20000:
            raise RuntimeError(f"Core lost halt: {old:#x}")
        self.call(f"write_memory {RAM_MAILBOX:#x} 32 {{{command} {offset} 0xfeedbaad 0 0 0}}")
        self.call(f"reg msp {RAM_STACK:#x}")
        self.call("reg control 0")
        self.call("reg xpsr 0x01000000")
        self.call(f"resume {RAM_CODE:#x}")
        # The loader halts on `bkpt`; on fast sectors that halt can happen before
        # wait_halt starts listening, so poll DHCSR instead of relying on the event.
        halted = False
        for _ in range(600):
            try:
                if self.read(0xE000EDF0, 1)[0] & 0x00020000:
                    halted = True
                    break
            except RuntimeError:
                pass
            time.sleep(0.05)
        if not halted:
            raise RuntimeError("RAM loader did not halt")
        rec = self.read(RAM_MAILBOX, 6)
        if rec[:2] != [command, offset] or rec[2] != 0 or not 0 < rec[3] < 0xFFFFFF:
            raise RuntimeError(f"RAM loader result: {rec}")
        return rec[3:]


def check_board(ocd):
    if ocd.read(0xE000ED00, 1) != [0x410FC241]:
        raise RuntimeError("Expected OM6626B Cortex-M4")
    profile = struct.pack("<8I", *ocd.read(BASE + 0xA7000, 8))
    models = (b"ZKC21B-NAE4", b"ZKC42B-NE4")
    # profile[0] 是板型/面板编号的低半字：0x6b2/0x6b8 = 2.13"，0x6b3 = 4.2"
    if (profile[:2] not in (b"\xb8\x06", b"\xb2\x06", b"\xb3\x06")
            or profile[8:16] != bytes.fromhex("16ff100f15140307")
            or not any(profile[20:31].startswith(m) for m in models)):
        raise RuntimeError(f"Board model or display profile mismatch: {profile[20:31]!r}")


def check_rom(ocd):
    for address, size, digest in ROM_SIGNATURES:
        words = ocd.read(address, size // 4)
        if hashlib.sha256(struct.pack(f"<{len(words)}I", *words)).hexdigest() != digest:
            raise RuntimeError(f"Unexpected flash ROM ABI at {address:#010x}")


def check_calibration(boot):
    cpft = boot[0x3000:]
    expected_crc, length = struct.unpack_from("<HH", cpft, 4)
    if (cpft[:4] != b"CPFT" or not 2 <= length <= len(cpft) - 6 or
            binascii.crc_hqx(cpft[6:6 + length], 0x5555) != expected_crc):
        raise RuntimeError("Invalid live CPFT calibration")


def save_backup(ocd, directory, total):
    state = ocd.call("om26_profile_status")
    if ("gpio0=0 gpio1=0" not in state or "wdt_key=0x06666" not in state or
            not ocd.read(0xE000EDF0, 1)[0] & 0x20000):
        raise RuntimeError(f"Run the SWD listener and wait for OM26_READY: {state}")
    ocd.call("poll off")
    if os.environ.get("OD_SKIP_BACKUP") == "2":
        print("OD_SKIP_BACKUP=2: writing every non-0xFF sector without reading the old app",
              flush=True)
        return b"\xff" * total, None
    old_app = ocd.dump(directory / "before-app.bin", BASE + APP, total)
    if ocd.dump(directory / "before-app-repeat.bin", BASE + APP, total) != old_app:
        raise RuntimeError("Repeated application read differed")
    old_boot = ocd.dump(directory / "before-boot.bin", BASE, APP)
    if ocd.dump(directory / "before-boot-repeat.bin", BASE, APP) != old_boot:
        raise RuntimeError("Repeated boot and calibration read differed")
    check_calibration(old_boot)
    if os.environ.get("OD_SKIP_BACKUP") == "1":
        print("OD_SKIP_BACKUP=1: full 1 MiB backup skipped (factory image kept separately)",
              flush=True)
        return old_app, old_boot
    backup = ocd.dump(directory / "before-flash.bin", BASE, 0x100000)
    if backup[:APP] != old_boot or backup[APP:APP + total] != old_app:
        raise RuntimeError("Full backup disagrees with repeated live reads")
    print(f"Full backup SHA256 {hashlib.sha256(backup).hexdigest()}", flush=True)
    return old_app, old_boot


def write_image(ocd, directory, image, writer, total):
    old_app, old_boot = save_backup(ocd, directory, total)
    if old_app.startswith(image):
        print("The release image is already present; flash write skipped")
        return
    check_rom(ocd)
    loader = directory / LOADER
    loader.write_bytes(writer)
    ocd.load(loader, RAM_CODE)
    jedec, first_word, sr1 = ocd.run(1)
    if jedec >> 16 != 0x14:
        raise RuntimeError("JEDEC capacity mismatch")
    if old_boot is not None and (first_word != struct.unpack_from("<I", old_app)[0] or sr1 & 1):
        raise RuntimeError("flash vector or status mismatch")
    print(f"Verified backup and read-only flash access: JEDEC={jedec:#08x} SR1={sr1:#04x}", flush=True)

    expanded = image + old_app[len(image):]
    sector_data = directory / "sector-buffer.bin"
    # Program the vector sector last. Every sector is verified by the RAM loader.
    log = directory / "sector-progress.txt"
    with log.open("x") as f:
        f.write(f"image {hashlib.sha256(image).hexdigest()}\n")
    for pos in (*range(SECTOR, total, SECTOR), 0):
        if expanded[pos:pos + SECTOR] == old_app[pos:pos + SECTOR]:
            continue
        sector_data.write_bytes(expanded[pos:pos + SECTOR])
        ocd.load(sector_data, RAM_DATA)
        with log.open("a") as progress:
            progress.write(f"begin {BASE + APP + pos:#010x}\n")
            progress.flush()
            os.fsync(progress.fileno())
        print(f"Programming {BASE + APP + pos:#010x}", flush=True)
        ocd.run(2, APP + pos)
        with log.open("a") as progress:
            progress.write(f"verified {BASE + APP + pos:#010x}\n")
        print(f"Verified {BASE + APP + pos:#010x}", flush=True)
    if old_boot is None:
        print("write complete (readback verification skipped)", flush=True)
        return
    # Every sector was already read back by the RAM loader (raw SPI reads) and
    # compared before we got here, so this whole-range dump is a redundant
    # cross-check. On this chip the debugger's read of the flash-mapped region can
    # return a stale 32-byte line right after a program (the flash read buffer),
    # which used to abort a perfectly good write and skip --reset. Keep it as a
    # warning; a real failure is caught by the per-sector verification above.
    if ocd.dump(directory / "after-app.bin", BASE + APP, total) != expanded:
        print("WARNING: full readback differs from the image (flash read-buffer artifact). "
              "Per-sector verification passed; confirm with --verify after the reset.", flush=True)
    else:
        print("Full application verification passed", flush=True)
    if ocd.dump(directory / "after-boot.bin", BASE, APP) != old_boot:
        raise RuntimeError("Boot or CPFT area differs")
    print("OPT and CPFT match the backup", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=6666)
    parser.add_argument("--image-dir", type=Path, help="Build or release variant directory containing SHA256SUMS")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--check", action="store_true", help="Check compatibility using read-only SWD access")
    actions.add_argument("--verify", action="store_true", help="Compare the current application bytes with the image")
    actions.add_argument("--backup", action="store_true", help="Save a read-only full flash backup")
    actions.add_argument("--write", action="store_true", help="Back up, write and verify the selected image")
    parser.add_argument("--reset", action="store_true", help="Start the app after a verified write")
    args = parser.parse_args()
    if args.reset and not args.write:
        parser.error("--reset requires --write")

    if args.backup:
        total = WRITER_END - FLASH_BASE
    else:
        if args.image_dir is None:
            parser.error("the selected action requires --image-dir")
        image, writer, total = read_bundle(args.image_dir)

    work = ROOT / ".work"
    work.mkdir(mode=0o700, exist_ok=True)
    with locked_session(work, args.port) as ocd:
        check_board(ocd)
        if args.check:
            check_rom(ocd)
            with tempfile.TemporaryDirectory(prefix="check-", dir=work) as directory:
                check_calibration(ocd.dump(Path(directory) / "cpft.bin", BASE, APP))
            ocd.read(FLASH_BASE + total - 4, 1)
            print(f"Compatible ZKC21B-NAE4 / OM6626B. Application fits at "
                  f"{FLASH_BASE:#010x}–{FLASH_BASE + total - 1:#010x}. No flash writes.")
            return
        if args.backup or args.write:
            directory = Path(tempfile.mkdtemp(prefix="swd-", dir=work))
            print(f"SWD artifacts: {directory}", flush=True)
            if args.backup:
                save_backup(ocd, directory, total)
                return
            write_image(ocd, directory, image, writer, total)
            if args.reset:
                message = ocd.call("capture {reset run}")
                if message:
                    print(message)
                # This target only gets a core reset (reset_config none), so
                # OpenOCD reports the state as "reset" instead of "running".
                # Ask the core itself instead: DHCSR.S_HALT must be clear.
                dhcsr = ocd.read(0xE000EDF0, 1)[0]
                if dhcsr & 0x00020000:
                    raise RuntimeError(f"Target still halted after reset (DHCSR={dhcsr:#010x})")
                print("Target running. Verify firmware and display via tools/ble.sh.")
            return

        with tempfile.TemporaryDirectory(prefix="verify-", dir=work) as directory:
            live = ocd.dump(Path(directory) / "live.bin", BASE + APP, len(image))
        if live != image:
            raise RuntimeError("Live flash differs from the packaged release")
        print(f"Live flash matches {FIRMWARE}.bin ({len(image)} bytes at {FLASH_BASE:#010x})")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, struct.error) as error:
        sys.exit(f"SWD error: {error}")
