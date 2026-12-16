#!/usr/bin/env python3
"""Upload an application image to an OTA-capable OpenDisplay tag over BLE.

The image must be the ``*.ota.bin`` file built by ``.toolchain/build_win.py``
(linked at OTA_APP_BASE).  The combined bootloader+app image used for SWD
flashing is rejected by its reset vector.

Example:
    python tools/ota_upload.py --name OD-21 --image path/to/opendisplay-zkc21b-nae4.ota.bin
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import hardware_smoke as hs  # noqa: E402  (sets up the HA-free import path)
from custom_components.opendisplay_zk import protocol as od  # noqa: E402


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="*.ota.bin application image")
    parser.add_argument("--name", help="device name prefix, e.g. OD-21")
    parser.add_argument("--address", help="BLE address (alternative to --name)")
    parser.add_argument(
        "--short-frames",
        action="store_true",
        help="use the iOS-compatible 20-byte frame path (firmware 0.2.14+)",
    )
    args = parser.parse_args()

    image = args.image.read_bytes()
    print(f"image: {args.image} ({len(image)} bytes)")

    name, address, device = await hs.discover(args.address, args.name)
    model = od.model_from_name(name) or od.MODEL_21
    connection = hs.TagConnection(address, device)
    client = hs.OpenDisplayClient(None, address, model, connection.factory)

    last = -1

    def progress(fraction: float) -> None:
        nonlocal last
        percent = int(fraction * 100)
        if percent >= last + 5 or percent == 100:
            last = percent
            print(f"  {percent:3d}%")

    print("uploading to OTA staging and rebooting ...")
    report = await client.async_ota(
        image, on_progress=progress, short_frames=args.short_frames
    )
    print(
        f"done: {report.image_bytes} bytes, {report.chunks} chunks, "
        f"{report.seconds:.1f} s, sha256={report.sha256}"
    )
    print("device is rebooting; the bootloader copies the image before the app starts.")


if __name__ == "__main__":
    asyncio.run(main())
