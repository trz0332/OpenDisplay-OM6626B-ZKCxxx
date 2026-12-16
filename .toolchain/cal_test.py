import asyncio
import datetime
import sys

from bleak import BleakClient, BleakScanner

SERVICE = "00002446-0000-1000-8000-00805f9b34fb"


async def main():
    found = await BleakScanner.discover(timeout=8.0, return_adv=True)
    dev = None
    for a, (d, adv) in found.items():
        if (adv.local_name or "").startswith("OD"):
            dev = d
            print("found", a, adv.local_name)
    if dev is None:
        print("device not found")
        return 1

    async with BleakClient(dev) as c:
        svc = c.services
        ch = None
        for s in svc:
            if s.uuid.lower() == SERVICE:
                ch = s.characteristics[0]
        notes = []
        await c.start_notify(ch, lambda _, d: notes.append(bytes(d)))

        async def cmd(payload, wait=4.0):
            notes.clear()
            await c.write_gatt_char(ch, payload, response=True)
            for _ in range(int(wait / 0.05)):
                if notes:
                    return notes[0]
                await asyncio.sleep(0.05)
            return None

        now = datetime.datetime.now()
        t = bytes([now.year & 0xff, now.year >> 8, now.month, now.day,
                   now.hour, now.minute, now.second, now.weekday() + 1, 0, 0])
        r = await cmd(bytes([0x00, 0xA0]) + t)
        print("time ->", r.hex() if r else "timeout", now.isoformat())
        r = await cmd(bytes([0x00, 0xA2, 0x01]), wait=6.0)
        print("mode ->", r.hex() if r else "timeout")
        for _ in range(60):
            await asyncio.sleep(0.5)
            if any(len(n) >= 2 and n[1] == 0x73 for n in notes):
                print("REFRESH OK")
                return 0
        print("refresh not seen")
        return 1


sys.exit(asyncio.run(main()))
