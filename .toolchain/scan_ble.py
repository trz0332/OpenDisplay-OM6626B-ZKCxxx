import asyncio
from bleak import BleakScanner

async def main():
    seen = {}
    def cb(dev, adv):
        name = (adv.local_name or dev.name or "")
        if not name.upper().startswith("OD"):
            return
        key = dev.address
        md = adv.manufacturer_data.get(0x2446)
        seen[key] = (name, adv.rssi, " ".join(f"{b:02x}" for b in md) if md else "-")
    s = BleakScanner(detection_callback=cb)
    await s.start()
    await asyncio.sleep(12)
    await s.stop()
    print(f"{'address':22} {'rssi':>5}  name")
    for a, (n, r, m) in sorted(seen.items(), key=lambda kv: kv[1][1], reverse=True):
        tag = "NEW(名字在主广播)" if "-2" in n and "BNE4" in n else "old"
        print(f"{a:22} {r:5}  {n:24} {tag}")
    print(f"\n共 {len(seen)} 台 OD* 设备")

asyncio.run(main())
