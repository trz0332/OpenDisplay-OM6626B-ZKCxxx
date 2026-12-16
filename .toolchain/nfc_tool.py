import argparse, asyncio, struct
from bleak import BleakClient, BleakScanner

CHAR = "00002446-0000-1000-8000-00805f9b34fb"
ADDR = "F7:D6:09:D5:D0:40"
CMD_REBOOT = bytes((0x00, 0x0F))
CMD_NFC_READ = bytes((0x00, 0x83, 0x00))

async def find(timeout=30.0):
    for _ in range(2):
        found = await BleakScanner.discover(timeout=timeout, return_adv=True)
        for dev, adv in found.values():
            if dev.address.upper() == ADDR:
                return dev
    return None

async def talk(frame, wait=8.0):
    dev = await find()
    if dev is None:
        raise SystemExit("device not found")
    async with BleakClient(dev) as client:
        q = asyncio.Queue()
        await client.start_notify(CHAR, lambda _h, d: q.put_nowait(bytes(d)))
        await client.write_gatt_char(CHAR, frame, response=True)
        try:
            return await asyncio.wait_for(q.get(), wait)
        except asyncio.TimeoutError:
            return None

def show(reply):
    if reply is None:
        print("no reply")
        return
    print("reply:", reply.hex(" "))
    if len(reply) >= 6 and reply[1] == 0x83 and reply[2] == 0x80:
        n = struct.unpack_from(">H", reply, 4)[0]
        data = reply[6:6 + n]
        print("NDEF raw:", data.hex(" "))
        if len(data) >= 5 and (data[0] & 0xD0) == 0xD0 and data[1] == 1 and data[3:4] == b"U":
            payload = data[4:4 + data[2]]
            print("URI:", payload[1:].decode("ascii", "replace"), "(prefix code", payload[0], ")")
        else:
            print("not a URI record (or truncated)")
    elif len(reply) >= 4 and reply[0] == 0xFF:
        print("NACK error:", hex(reply[3]))

async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("read", "reboot", "diag", "write"))
    ap.add_argument("--uri", default="https://frp.52hengshan.com:10996/tag?n=ODD5D040")
    a = ap.parse_args()
    if a.action == "write":
        uri = a.uri.encode("ascii")
        frame = bytes((0x00, 0x83, 0x01, 0x01, (len(uri) >> 8) & 0xFF, len(uri) & 0xFF)) + uri
        print("writing", len(uri), "bytes:", a.uri)
        show(await talk(frame, wait=10.0))
        return
    if a.action == "diag":
        r = await talk(bytes((0x00, 0x83, 0x7F)), wait=6.0)
        print("diag:", None if r is None else r.hex(" "))
        if r and len(r) >= 19 and r[:4] == b"\x00\x83\x7f\x01":
            stages = ("none","display_busy","read_cc","cc_format","cc_read_only","read_user_block",
                      "ndef_layout","capacity","encode_payload","preserve_other_data","eeprom_write",
                      "read_after_write","compare_after_write","success")
            phases = ("none","not_initialized","invalid_arguments","swd_active","pins_in_use",
                      "transmit","transmit_stop","receive","receive_stop","success")
            print("  operation:", "read" if r[4] == 0 else r[4])
            print("  stage:", stages[r[5]] if r[5] < len(stages) else r[5])
            print("  block:", r[6], " i2c_phase:", phases[r[7]] if r[7] < len(phases) else r[7])
            print("  pins: scl=%d sda=%d gpio19=%d" % (r[8] & 1, (r[8] >> 1) & 1, (r[8] >> 2) & 1))
            print("  cc:", r[15:19].hex(" "))
        return
    if a.action == "read":
        show(await talk(CMD_NFC_READ))
    else:
        r = await talk(CMD_REBOOT, wait=3.0)
        print("reboot sent, reply:", None if r is None else r.hex(" "))

asyncio.run(main())
