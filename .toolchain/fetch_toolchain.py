#!/usr/bin/env python3
"""Download and verify xPack arm-none-eabi-gcc 12.3.1-1.2 (Windows x64).

The compiler is a ~1 GB third-party binary distribution, so it is kept out of
the Git repository.  Running this once places it beside the build scripts in
``.toolchain/xpack-arm-none-eabi-gcc-12.3.1-1.2``; ``build_win.py`` finds it
there.  The archive is verified against the SHA-256 published with the xPack
release before it is extracted.

Usage:
    python .toolchain/fetch_toolchain.py
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLCHAIN_NAME = "xpack-arm-none-eabi-gcc-12.3.1-1.2"
TOOLCHAIN_DIR = HERE / TOOLCHAIN_NAME
URL = (
    "https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/"
    "releases/download/v12.3.1-1.2/"
    f"{TOOLCHAIN_NAME}-win32-x64.zip"
)
SHA256 = "cb5e2be31fcfc7c78390041efc5602f22266f21ed968443827898fa4c47c6f20"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    compiler = TOOLCHAIN_DIR / "bin" / "arm-none-eabi-gcc.exe"
    if compiler.is_file():
        print(f"toolchain already present: {TOOLCHAIN_DIR}")
        return

    HERE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HERE) as temporary:
        archive = Path(temporary) / "toolchain.zip"
        print(f"downloading {URL}")
        with urllib.request.urlopen(URL, timeout=120) as response, archive.open("wb") as out:
            shutil.copyfileobj(response, out, length=1 << 20)
        size_mb = archive.stat().st_size / (1024 * 1024)
        print(f"downloaded {size_mb:.1f} MiB; verifying SHA-256 ...")
        actual = sha256_file(archive)
        if actual != SHA256:
            archive.unlink()
            raise SystemExit(
                f"SHA-256 mismatch:\n  expected {SHA256}\n  actual   {actual}"
            )
        print("SHA-256 OK; extracting ...")
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                target = (Path(temporary) / member.filename).resolve()
                if Path(temporary).resolve() not in target.parents and target != Path(temporary).resolve():
                    raise SystemExit(f"unsafe path in archive: {member.filename}")
            bundle.extractall(HERE)

    if not compiler.is_file():
        matches = list(HERE.glob("xpack-arm-none-eabi-gcc-*/bin/arm-none-eabi-gcc.exe"))
        if len(matches) == 1:
            actual_dir = matches[0].parents[1]
            if actual_dir != TOOLCHAIN_DIR:
                if TOOLCHAIN_DIR.exists():
                    shutil.rmtree(TOOLCHAIN_DIR)
                actual_dir.rename(TOOLCHAIN_DIR)
        if not compiler.is_file():
            raise SystemExit(
                f"extracted, but compiler not found at {compiler}\n"
                f"contents: {[p.name for p in HERE.iterdir()]}"
            )
    print(f"toolchain ready: {TOOLCHAIN_DIR}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, urllib.error.URLError) as error:
        sys.exit(f"toolchain download failed: {error}")
