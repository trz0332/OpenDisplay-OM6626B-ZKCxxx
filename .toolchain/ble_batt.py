#!/usr/bin/env python3
"""Read the battery field from a ZKC21B over BLE.

Scans for the OD* advertisement, decodes the 16-byte manufacturer data
(company id 0x2446 + MsdAdvertisement), then connects and asks the device for
the precise reading with the vendor command 0x00A4:

    [0x00, 0xA4, mv_lo, mv_hi, code_lo, code_hi, alt_lo, alt_hi, flags]

Usage:
    python ble_batt.py [--name-prefix OD] [--scan 12]
"""

import argparse
import asyncio
import struct
import sys

from bleak import BleakClient, BleakScanner

OD_COMPANY = 0x2446
CHAR = "00002446-0000-1000-8000-00805f9b34fb"

FLAGS = {
    0x01: "GPIO12 valid",
    0x02: "VBAT channel valid",
    0x04: "value from VBAT channel",
    0x08: "cross-checked",
    0x10: "deferred (panel busy)",
}


def describe_flags(bits):
    return ", ".join(name for bit, name in FLAGS.items() if bits & bit) or "none"


def decode_msd(data):
    """battery_voltage_low and status are the last two bytes of the 16-byte MSD.

    bleak hands us the manufacturer data with the company id already stripped,
    so it is the 14 bytes after it."""
    if len(data) < 2:
        return None
    low = data[-2]
    status = data[-1]
    v10 = low | ((status & 0x01) << 8)
    return v10, status


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name-prefix", default="OD")
    ap.add_argument("--scan", type=float, default=12.0)
    args = ap.parse_args()

    print(f"scanning {args.scan:.0f} s for {args.name_prefix}* ...", flush=True)
    found = await BleakScanner.discover(timeout=args.scan, return_adv=True)
    target = None
    for device, adv in found.values():
        name = device.name or adv.local_name or ""
        if not name.startswith(args.name_prefix):
            continue
        print(f"  {device.address}  {name}  rssi={adv.rssi}")
        target = (device, adv, name)
    if not target:
        print("no matching device", file=sys.stderr)
        return 1

    device, adv, name = target
    msd = adv.manufacturer_data.get(OD_COMPANY)
    if msd is None:
        print(f"advertisement has no 0x{OD_COMPANY:04X} manufacturer data", file=sys.stderr)
        return 1
    v10, status = decode_msd(msd)
    print(f"MSD raw: {msd.hex(' ')}")
    print(f"MSD battery: {v10 * 10} mV (10 mV units, status=0x{status:02x})")

    async with BleakClient(device) as client:
        # The firmware pulls its next battery sample forward 2 s after a client
        # connects, so wait for that sample before asking.
        await asyncio.sleep(3.0)
        queue = asyncio.Queue()
        await client.start_notify(CHAR, lambda _h, data: queue.put_nowait(bytes(data)))
        await client.write_gatt_char(CHAR, bytes((0x00, 0xA4)), response=True)
        reply = await asyncio.wait_for(queue.get(), 10.0)
        print(f"0x00A4 reply: {reply.hex(' ')}")
        if len(reply) >= 9 and reply[0] == 0x00 and reply[1] == 0xA4:
            mv, code, alt = struct.unpack_from("<HhH", reply, 2)
            print(f"  voltage : {mv} mV")
            print(f"  code    : {code if code else 0} (0x{code & 0xffff:04x})")
            print(f"  alt code: {alt if alt else 0} (0x{alt:04x})")
            print(f"  flags   : 0x{reply[8]:02x} ({describe_flags(reply[8])})")
        else:
            print("  unexpected reply", file=sys.stderr)
            return 1
        await client.stop_notify(CHAR)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        raise SystemExit(130)
