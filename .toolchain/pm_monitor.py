import asyncio, time, collections, sys
from bleak import BleakScanner

DURATION = int(sys.argv[1]) if len(sys.argv) > 1 else 300
state = {}   # addr -> [name, counter, packets, last_seen]

def cb(dev, adv):
    md = adv.manufacturer_data.get(0x2446)
    name = adv.local_name or dev.name or ""
    if not name.upper().startswith("OD") and not md:
        return
    cnt = None
    if md and len(md) >= 4:
        cnt = md[2] | (md[3] << 8)
    s = state.get(dev.address)
    if s is None:
        state[dev.address] = [name, cnt, 1, time.time()]
    else:
        s[0] = name or s[0]
        s[1] = cnt
        s[2] += 1
        s[3] = time.time()

async def main():
    sc = BleakScanner(detection_callback=cb)
    await sc.start()
    t0 = time.time()
    while time.time() - t0 < DURATION:
        await asyncio.sleep(10)
        el = int(time.time() - t0)
        rows = []
        for a, (n, c, p, ts) in state.items():
            age = time.time() - ts
            if age < 15:
                rows.append(f"{n[:20]:20} cnt={c if c is not None else '-':>5} pkts={p:3d} age={age:4.1f}s")
        print(f"[{el:3d}s] " + (" | ".join(rows) if rows else "(看不见任何 OD 设备)"))
        sys.stdout.flush()
    await sc.stop()

asyncio.run(main())
