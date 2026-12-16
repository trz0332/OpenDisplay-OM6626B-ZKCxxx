import asyncio
import struct
import sys

from bleak import BleakClient, BleakScanner

CTS_UUID = "00002a2b-0000-1000-8000-00805f9b34fb"


async def main(ppm):
    found = await BleakScanner.discover(timeout=10.0, return_adv=True)
    target = None
    for addr, (dev, adv) in found.items():
        if (adv.local_name or "").startswith("OD"):
            target = dev
            print("found", addr, adv.local_name)
    if target is None:
        print("device not found")
        return 1
    payload = struct.pack("<h", ppm)
    async with BleakClient(target) as client:
        await client.write_gatt_char(CTS_UUID, payload, response=True)
        print("ppm set to", ppm)
    return 0


sys.exit(asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 0)))
