"""Validate the files used by the ZKC26B OpenOCD flasher."""

import argparse
import hashlib
from pathlib import Path
import struct
import sys

from verify_image import FLASH_BASE, verify


FIRMWARE = "opendisplay-zkc26b-nae4"
LOADER = "ram-flash.bin"
FILES = (f"{FIRMWARE}.bin", f"{FIRMWARE}.hex", LOADER)
SECTOR = 4096
# Writable application range: 0x404000..0x452000 (312 KB). Same bound as
# END_SECTOR in tools/ram-flash.c and FLASH_END in tools/verify_image.py.
# 0x452000..0x454FFF is reserved for the firmware's image store and must not be
# touched by the flasher, and boot + CPFT (0x400000..0x404000) stay protected by
# FIRST_SECTOR in the RAM writer.
WRITER_END = 0x00452000


def read_bundle(directory: Path):
    sums = {}
    for line in (directory / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, name = line.split()
        if name not in FILES or name in sums:
            raise ValueError(f"Unexpected or duplicate checksum entry: {name}")
        sums[name] = digest
    if set(sums) != set(FILES):
        raise ValueError("SHA256SUMS must cover the BIN, HEX and SRAM writer")
    blobs = []
    for name in FILES:
        blob = (directory / name).read_bytes()
        if hashlib.sha256(blob).hexdigest() != sums[name]:
            raise ValueError(f"SHA-256 mismatch for {name}")
        blobs.append(blob)
    image, ihex, loader = blobs
    total = (len(image) + SECTOR - 1) // SECTOR * SECTOR
    if FLASH_BASE + total > WRITER_END:
        raise ValueError("Image exceeds the sector range supported by the OpenOCD writer")
    if not 4 <= len(loader) <= 0x800 or len(loader) % 4:
        raise ValueError("Unexpected SRAM writer size")
    try:
        verify(image, ihex.decode("ascii"))
    except (AssertionError, struct.error) as error:
        raise ValueError(f"Invalid image: {error}") from error
    return image, loader, total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    try:
        _, _, total = read_bundle(parser.parse_args().directory)
        print(f"Verified SHA-256 and application range {FLASH_BASE:#010x}–{FLASH_BASE + total - 1:#010x}")
    except (OSError, ValueError) as error:
        sys.exit(f"Image error: {error}")
