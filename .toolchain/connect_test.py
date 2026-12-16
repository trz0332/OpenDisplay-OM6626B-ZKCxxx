import asyncio, datetime
from bleak import BleakClient, BleakScanner
SERVICE="00002446-0000-1000-8000-00805f9b34fb"
async def main():
    dev=None
    for i in range(6):
        f=await BleakScanner.discover(timeout=4.0, return_adv=True)
        od=[(a,adv.local_name) for a,(d,adv) in f.items() if (adv.local_name or '').startswith('OD')]
        print('scan',i,od)
        for a,(d,adv) in f.items():
            if (adv.local_name or '').startswith('OD'): dev=d
        if dev: break
        await asyncio.sleep(1)
    if not dev:
        print('NO DEVICE'); return 1
    try:
        async with BleakClient(dev, timeout=20) as c:
            print('CONNECTED', c.is_connected)
            s=None
            for sv in c.services:
                if sv.uuid.lower()==SERVICE: s=sv
            ch=s.characteristics[0]
            now=datetime.datetime.now()
            t=bytes([now.year&0xff,now.year>>8,now.month,now.day,now.hour,now.minute,now.second,0,0,0])
            await c.write_gatt_char(ch, bytes([0x00,0xA0])+t, response=True)
            await c.write_gatt_char(ch, bytes([0x00,0xA2,0x01]), response=True)
            print('TIME+CAL SENT')
            await asyncio.sleep(2)
    except Exception as e:
        print('CONNECT ERR', type(e).__name__, e); return 1
    return 0
asyncio.run(main())
