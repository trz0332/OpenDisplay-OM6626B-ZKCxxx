import asyncio
import datetime
import struct
import sys

from bleak import BleakClient, BleakScanner

CTS_UUID = "00002a2b-0000-1000-8000-00805f9b34fb"


async def main():
    print("scanning...")
    found = await BleakScanner.discover(timeout=10.0, return_adv=True)
    target = None
    for addr, (dev, adv) in found.items():
        name = adv.local_name or ""
        if name.startswith("OD"):
            print("found", addr, name, "rssi", adv.rssi)
            target = dev
    if target is None:
        print("device not found")
        return 1

    now = datetime.datetime.now()
    weekday = now.isoweekday()  # 1=Monday .. 7=Sunday
    payload = struct.pack(
        "<HBBBBBBB", now.year, now.month, now.day, now.hour, now.minute,
        now.second, weekday, 0
    ) + b"\x00"
    print("writing CTS:", payload.hex(" "), now.isoformat())

    async with BleakClient(target) as client:
        await client.write_gatt_char(CTS_UUID, payload, response=True)
        print("CTS write ok")
        await asyncio.sleep(0.5)
    return 0


sys.exit(asyncio.run(main()))
