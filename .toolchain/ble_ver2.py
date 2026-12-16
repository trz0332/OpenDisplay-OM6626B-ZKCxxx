import asyncio, sys, time
from bleak import BleakScanner, BleakClient
TARGET = sys.argv[1] if len(sys.argv) > 1 else "F7:D6:09:D5:D0:40"
CHAR = "00002446-0000-1000-8000-00805f9b34fb"

async def main():
    seen = False
    def cb(dev, adv):
        nonlocal seen
        if dev.address.upper() == TARGET.upper():
            seen = True
    s = BleakScanner(detection_callback=cb)
    await s.start()
    t0 = time.time()
    while not seen and time.time() - t0 < 60:
        await asyncio.sleep(0.5)
    print("seen:", seen, f"after {time.time()-t0:.1f}s")
    if not seen:
        await s.stop(); return
    await asyncio.sleep(0.5)
    await s.stop()
    try:
        async with BleakClient(TARGET, timeout=25) as cl:
            print("connected")
            fut = asyncio.get_event_loop().create_future()
            def on_n(_h, d):
                if not fut.done(): fut.set_result(bytes(d))
            await cl.start_notify(CHAR, on_n)
            await cl.write_gatt_char(CHAR, bytes([0x00, 0x43]), response=True)
            r = await asyncio.wait_for(fut, timeout=6)
            print("resp:", " ".join(f"{b:02x}" for b in r))
            n = r[4]; sha = r[5:5+n].decode("ascii","replace")
            patch = r[5+n] if len(r) > 5+n else -1
            print(f"VERSION {r[2]}.{r[3]}.{patch}  build {sha}")
    except Exception as e:
        print("connect failed:", e)

asyncio.run(main())
