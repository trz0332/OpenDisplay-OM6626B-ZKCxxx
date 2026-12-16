#!/usr/bin/env python3
"""Small SWD helper for the ZKC21B: read memory / dump flash / inspect globals.

The OpenOCD listener (tools/openocd + .toolchain/apply-profile-zkc21b.tcl) must
be running and have reached OM26_READY.  Talks the same Tcl-RPC-over-socket that
tools/flash.py uses, so nothing else is needed.

Symbols are read with their real size from the ELF symbol table, so 8- and
16-bit debug counters do not turn into garbage.

Usage:
    python swd_read.py read 0x2000A500 4
    python swd_read.py dump 0x00404000 0x30000 D:/.../live-app.bin
    python swd_read.py sym --elf <elf> od_batt_mv od_batt_code
    python swd_read.py globals --elf <elf> [names...]
    python swd_read.py halt | resume
"""

import argparse
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

PORT_DEFAULT = 6666
NM_CANDIDATES = (
    "arm-none-eabi-nm",
    "arm-none-eabi-nm.exe",
    "D:/Tools/xpack-arm-none-eabi-gcc-12.3.1-1.2/bin/arm-none-eabi-nm.exe",
)

DEFAULT_SYMBOLS = [
    "od_batt_mv", "od_batt_code", "od_batt_alt", "od_batt_flags", "od_batt_count",
    "od_adv_running", "od_adv_intv", "od_adv_stops", "od_adv_tries", "od_adv_err",
    "od_sleep_block", "od_loops", "od_deep_sleeps",
    "advertise_pending", "advertise_next", "fast_adv_until", "connection",
]


def nm_binary():
    if os.environ.get("ARM_NM"):
        return os.environ["ARM_NM"]
    for candidate in NM_CANDIDATES:
        found = shutil.which(candidate)
        if found:
            return found
        if Path(candidate).is_file():
            return candidate
    raise SystemExit("arm-none-eabi-nm not found; set ARM_NM to its path")


class OpenOCD:
    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=7)
        self.sock.settimeout(60)
        self.pending = b""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.sock.close()

    def call(self, script):
        self.sock.sendall(
            f"if {{[catch {{{script}}} reason]}} {{list ERROR $reason}} else {{list OK $reason}}".encode()
            + b"\x1a")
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

    def read_bytes(self, address, count):
        text = self.call(f"read_memory {address:#x} 8 {count}")
        data = bytes(int(w, 0) for w in text.split())
        if len(data) != count:
            raise RuntimeError(f"Short byte read at {address:#x}")
        return data

    def dump(self, path, address, size):
        self.call(f"dump_image {{{path}}} {address:#x} {size:#x}")
        if Path(path).stat().st_size != size:
            raise RuntimeError(f"Short dump at {address:#x}")


def nm_symbols(elf, names):
    out = subprocess.run([nm_binary(), "-S", str(elf)], capture_output=True, text=True, check=True)
    table = {}
    for line in out.stdout.splitlines():
        parts = line.split()
        if len(parts) == 4:
            table[parts[3]] = (int(parts[0], 16), int(parts[1], 16))
    missing = [n for n in names if n not in table]
    if missing:
        raise SystemExit(f"symbols not found in {elf}: {' '.join(missing)}")
    return {n: table[n] for n in names}


def decode(data):
    return int.from_bytes(data, "little", signed=False)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=PORT_DEFAULT)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_read = sub.add_parser("read")
    p_read.add_argument("address", type=lambda s: int(s, 0))
    p_read.add_argument("count", type=lambda s: int(s, 0))

    p_dump = sub.add_parser("dump")
    p_dump.add_argument("address", type=lambda s: int(s, 0))
    p_dump.add_argument("size", type=lambda s: int(s, 0))
    p_dump.add_argument("out")

    p_sym = sub.add_parser("sym")
    p_sym.add_argument("--elf", required=True)
    p_sym.add_argument("names", nargs="+")

    p_glob = sub.add_parser("globals")
    p_glob.add_argument("--elf", required=True)
    p_glob.add_argument("names", nargs="*")

    sub.add_parser("halt")
    sub.add_parser("resume")
    sub.add_parser("reset")

    p_poke = sub.add_parser("poke")
    p_poke.add_argument("address", type=lambda s: int(s, 0))
    p_poke.add_argument("value", type=lambda s: int(s, 0))
    p_poke.add_argument("--size", type=int, default=1, choices=(1, 2, 4))

    args = ap.parse_args()

    if args.cmd == "poke":
        with OpenOCD(args.port) as ocd:
            ocd.call("halt")
            try:
                ocd.call(f"write_memory {args.address:#x} {args.size * 8} {{{args.value}}}")
                back = ocd.read_bytes(args.address, args.size)
                print(f"{args.address:#010x} <- {args.value} ; readback {back.hex(' ')}")
            finally:
                ocd.call("resume")
        return

    if args.cmd == "halt":
        with OpenOCD(args.port) as ocd:
            ocd.call("halt")
            print(f"halted: DHCSR={ocd.read(0xE000EDF0, 1)[0]:#010x}")
        return

    if args.cmd == "resume":
        with OpenOCD(args.port) as ocd:
            ocd.call("resume")
            print("resumed")
        return

    if args.cmd == "reset":
        with OpenOCD(args.port) as ocd:
            print(ocd.call("capture {reset run}"))
            print(f"DHCSR={ocd.read(0xE000EDF0, 1)[0]:#010x}")
        return

    if args.cmd == "read":
        with OpenOCD(args.port) as ocd:
            ocd.call("halt")
            try:
                print(" ".join(f"{w:#010x}" for w in ocd.read(args.address, args.count)))
            finally:
                ocd.call("resume")
        return

    if args.cmd == "dump":
        with OpenOCD(args.port) as ocd:
            ocd.dump(args.out, args.address, args.size)
        print(f"dumped {args.size:#x} bytes from {args.address:#010x} -> {args.out}")
        return

    if args.cmd == "sym":
        for name, (address, size) in nm_symbols(args.elf, args.names).items():
            print(f"{address:#010x} size={size:<4} {name}")
        return

    names = args.names or DEFAULT_SYMBOLS
    symbols = nm_symbols(args.elf, names)
    with OpenOCD(args.port) as ocd:
        ocd.call("halt")
        try:
            for name, (address, size) in symbols.items():
                raw = ocd.read_bytes(address, max(size, 1))
                value = decode(raw)
                print(f"{name:18s} @ {address:#010x} = {value:>12} (0x{value:0{max(size,1) * 2}x})")
                if size > 8:
                    print(f"                   bytes: {raw.hex(' ')}")
        finally:
            try:
                ocd.call("resume")
            except RuntimeError as error:
                print(f"warning: could not resume: {error}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError) as error:
        sys.exit(f"SWD error: {error}")
