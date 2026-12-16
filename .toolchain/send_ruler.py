import asyncio, sys
from bleak import BleakClient, BleakScanner
SERVICE="00002446-0000-1000-8000-00805f9b34fb"
async def main():
    found=await BleakScanner.discover(timeout=8.0, return_adv=True)
    dev=None
    for a,(d,adv) in found.items():
        if (adv.local_name or '').startswith('OD'): dev=d
    if dev is None: print('not found'); return 1
    async with BleakClient(dev) as c:
        ch=None
        for s in c.services:
            if s.uuid.lower()==SERVICE: ch=s.characteristics[0]
        if ch is None: print('service not found'); return 1
        notes=[]
        await c.start_notify(ch, lambda _,d: notes.append(bytes(d)))
        await c.write_gatt_char(ch, bytes([0x00,0xA2,0x02]), response=True)
        print('ruler mode sent')
        await asyncio.sleep(3)
    return 0
sys.exit(asyncio.run(main()))
