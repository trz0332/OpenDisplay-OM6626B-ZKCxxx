"""One-shot DIRECT_WRITE image upload for the OM6626B port firmware."""
import asyncio
import sys

from bleak import BleakClient, BleakScanner

SERVICE = "00002446-0000-1000-8000-00805f9b34fb"
CHAR = "00002a00-0000-1000-8000-00805f9b34fb"  # placeholder, resolved below

W, H = 122, 250
BYTES = W * H // 4


def make_frame():
    """连续 2bpp：按像素流打包，122*250/4 = 7625 字节"""
    out = bytearray()
    total = W * H
    for i in range(0, total, 4):
        b = 0
        for k in range(4):
            idx = i + k
            if idx >= total:
                c = 1
            else:
                y = idx // W
                c = 0 if y < 40 else 2 if y < 80 else 3 if y < 120 else 1
            b |= (c & 3) << (6 - 2 * k)
        out.append(b)
    return bytes(out)


async def main():
    print("scanning ...")
    found = await BleakScanner.discover(timeout=8.0, return_adv=True)
    dev = None
    for addr, (d, adv) in found.items():
        if (adv.local_name or "").startswith("OD"):
            dev = d
            print("found", addr, adv.local_name)
    if dev is None:
        print("device not found")
        return 1

    data = make_frame()
    assert len(data) == BYTES, (len(data), BYTES)
    print("frame bytes", len(data))

    async with BleakClient(dev) as client:
        svc = client.services
        target = None
        for s in svc:
            if s.uuid.lower() == SERVICE:
                for c in s.characteristics:
                    print("char", c.uuid, c.properties)
                    target = c
        if target is None:
            print("service 0x2446 not found")
            return 1

        notes = []
        await client.start_notify(target, lambda _, d: notes.append(bytes(d)))

        async def send(payload, wait=3.0):
            notes.clear()
            await client.write_gatt_char(target, payload, response=True)
            for _ in range(int(wait / 0.05)):
                if notes:
                    return notes[0]
                await asyncio.sleep(0.05)
            return None

        r = await send(bytes([0x00, 0x70]))
        print("START ->", r.hex() if r else "timeout")
        if not r or r[0] != 0:
            return 1

        pos, blocks = 0, 0
        while pos < len(data):
            chunk = data[pos:pos + 200]
            r = await send(bytes([0x00, 0x71]) + chunk, wait=5.0)
            blocks += 1
            if not r or r[0] != 0:
                print("DATA block", blocks, "->", r.hex() if r else "timeout")
                return 1
            pos += len(chunk)
        print("DATA ok", blocks, "blocks")

        r = await send(bytes([0x00, 0x72, 0x00]), wait=5.0)
        print("END ->", r.hex() if r else "timeout")

        for _ in range(240):
            await asyncio.sleep(0.5)
            for n in notes:
                if len(n) >= 2 and n[1] == 0x73:
                    print("REFRESH OK")
                    return 0
        print("refresh notification not seen")
        return 1


sys.exit(asyncio.run(main()))
