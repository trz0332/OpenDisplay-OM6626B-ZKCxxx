import asyncio, sys
from bleak import BleakScanner, BleakClient

SERVICE = "00002446-0000-1000-8000-00805f9b34fb"
CHAR    = "00002446-0000-1000-8000-00805f9b34fb"
CMD_VERSION = 0x0043

async def main():
    target = sys.argv[1] if len(sys.argv) > 1 else None
    print("扫描 OD* 设备…")
    found = {}
    def cb(dev, adv):
        name = adv.local_name or dev.name or ""
        if name.upper().startswith("OD"):
            found[dev.address] = name
    s = BleakScanner(detection_callback=cb)
    await s.start(); await asyncio.sleep(8); await s.stop()
    for a, n in found.items():
        print(f"  {a}  {n}")
    cand = [a for a, n in found.items() if target is None or target.lower() in n.lower() or target == a]
    if not cand:
        print("没有可连接的目标"); return
    addr = cand[0]
    print(f"\n连接 {addr} ({found[addr]}) …")
    async with BleakClient(addr, timeout=20) as cl:
        print("已连接")
        got = asyncio.get_event_loop().create_future()
        def on_notify(_h, data):
            if not got.done():
                got.set_result(bytes(data))
        await cl.start_notify(CHAR, on_notify)
        await cl.write_gatt_char(CHAR, bytes([CMD_VERSION >> 8, CMD_VERSION & 0xff]), response=True)
        resp = await asyncio.wait_for(got, timeout=5)
        print("响应:", " ".join(f"{b:02x}" for b in resp))
        sha_len = resp[4]
        sha = resp[5:5+sha_len].decode("ascii", "replace")
        patch = resp[5+sha_len] if len(resp) > 5+sha_len else 0
        print(f"固件版本: {resp[2]}.{resp[3]}.{patch}   build {sha}")

asyncio.run(main())
