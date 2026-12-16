import asyncio, time, collections
from bleak import BleakScanner

COUNT = collections.Counter()
NAMES = {}
LAST = {}

async def main():
    def cb(dev, adv):
        name = (adv.local_name or dev.name or "")
        if not name.upper().startswith("OD"):
            return
        COUNT[dev.address] += 1
        NAMES[dev.address] = name
        LAST[dev.address] = time.time()
    s = BleakScanner(detection_callback=cb)
    await s.start()
    t0 = time.time()
    while time.time() - t0 < 45:
        await asyncio.sleep(5)
        if COUNT:
            print(f"  t+{int(time.time()-t0):2d}s  " + "  ".join(f"{NAMES[a][:22]}:{COUNT[a]}" for a in COUNT))
    await s.stop()
    print("\n32 秒统计（间隔 ≈ 时间/包数）:")
    span = time.time() - t0
    for a, n in COUNT.most_common():
        print(f"  {a}  {NAMES[a]:24}  {n:3d} 包  ≈ {span/n:.2f} s/包")

asyncio.run(main())
