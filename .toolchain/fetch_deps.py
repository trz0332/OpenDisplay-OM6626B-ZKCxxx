#!/usr/bin/env python3
"""Fetch and verify the dependencies for OpenDisplay-OM6626B.

Mirrors tools/fetch-sdk.sh, tools/fetch-uzlib.sh and tools/fetch-qrcode.sh
without requiring sh/curl/tar executables.
"""

import hashlib
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if not (ROOT / "targets").is_dir():
    ROOT = ROOT / "OpenDisplay-OM6626B"
TOOLS = ROOT / "tools"
DEPS = ROOT / "targets/om6626/.deps"

SDK_REV = "8c6818d8d9adec6ff20ff3d51acd1e0ab660fa21"
SDK_TARBALL = f"https://codeload.github.com/zxcirr/freeink/tar.gz/{SDK_REV}"

JOBS = [
    (
        DEPS / "uzlib",
        "https://raw.githubusercontent.com/OpenDisplay/Firmware/"
        "2cd03dbec89d35d208890e6ce2404faba7e01aeb/lib/uzlib",
        TOOLS / "uzlib.sha256",
    ),
    (
        DEPS / "qrcode",
        "https://raw.githubusercontent.com/OpenDisplay/Firmware_Unified/"
        "8cf27e2d2aaea9638e26ca20ad0e630340472353/third_party/qrcode",
        TOOLS / "qrcode.sha256",
    ),
]


def parse_manifest(path):
    entries = []
    for line in path.read_text(encoding="ascii").splitlines():
        line = line.strip()
        if not line:
            continue
        digest, name = line.split()
        entries.append((digest.lower(), name))
    return entries


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(dest, base, manifest):
    entries = parse_manifest(manifest)
    dest.mkdir(parents=True, exist_ok=True)
    for digest, name in entries:
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and sha256_file(target) == digest:
            print(f"  ok   {name}")
            continue
        data = urllib.request.urlopen(f"{base}/{name}", timeout=90).read()
        actual = hashlib.sha256(data).hexdigest()
        if actual != digest:
            sys.exit(f"  BAD  {name}: {actual} != {digest}")
        target.write_bytes(data)
        print(f"  get  {name} ({len(data)} bytes)")


def fetch_sdk():
    dest = DEPS / "freeink/sdk"
    stamp = dest / ".freeink-revision"
    if stamp.is_file() and stamp.read_text().strip() == SDK_REV:
        print(f"  ok   sdk @ {SDK_REV[:7]}")
        return
    print(f"  get  freeink sdk @ {SDK_REV[:7]} (tarball)")
    with tempfile.TemporaryDirectory(dir=DEPS) as tmp:
        tmp = Path(tmp)
        archive = tmp / "freeink.tar.gz"
        urllib.request.urlretrieve(SDK_TARBALL, archive)
        with tarfile.open(archive, "r:gz") as tar:
            members = [m for m in tar.getmembers() if m.name.startswith(f"freeink-{SDK_REV}/sdk/")]
            probe = "/sdk/hal/device/om6626/rom_lib/current/GCC/rom_lib_ble_1peripheral.a"
            if not any(m.name.endswith(probe) for m in members):
                sys.exit("  BAD  unexpected tarball layout (rom_lib_ble_1peripheral.a missing)")
            tar.extractall(tmp / "stage", members=members, filter="data")
        staged = tmp / "stage" / f"freeink-{SDK_REV}" / "sdk"
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(staged), dest)
    stamp.write_text(SDK_REV)
    print(f"  ok   sdk extracted ({sum(1 for _ in dest.rglob('*') if _.is_file())} files)")


if __name__ == "__main__":
    print("freeink sdk:")
    fetch_sdk()
    for dest, base, manifest in JOBS:
        print(f"{dest.name}:")
        fetch(dest, base, manifest)
    print("dependencies verified")
