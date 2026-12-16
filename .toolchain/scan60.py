import asyncio, time, collections
from bleak import BleakScanner
COUNT = collections.Counter(); NAMES = {}
async def main():
    def cb(dev, adv):
        name = (adv.local_name or dev.name or "")
        if not name.upper().startswith("OD"): return
        COUNT[dev.address] += 1; NAMES[dev.address] = name
    s = BleakScanner(detection_callback=cb)
    await s.start()
    t0 = time.time()
    while time.time() - t0 < 60:
        await asyncio.sleep(10)
    await s.stop()
    print(f"60 秒内看到的 OD* 设备（{len(COUNT)} 台）:")
    for a, n in COUNT.most_common():
        mark = "  <-- 新名字!" if "BNE4" in NAMES[a] else ""
        print(f"  {a}  {NAMES[a]:24} {n:3d} 包{mark}")
asyncio.run(main())
