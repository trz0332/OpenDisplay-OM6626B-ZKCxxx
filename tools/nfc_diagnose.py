"""Read NFC diagnostics from an OM6626B tag over BLE."""

import argparse
import asyncio
import json

from bleak import BleakClient, BleakScanner


UUID = "00002446-0000-1000-8000-00805f9b34fb"
NFC_STAGES = (
    "none", "display_busy", "read_cc", "cc_format", "cc_read_only", "read_user_block",
    "ndef_layout", "capacity", "encode_payload", "preserve_other_data", "eeprom_write",
    "read_after_write", "compare_after_write", "success",
)
I2C_PHASES = (
    "none", "not_initialized", "invalid_arguments", "swd_active", "pins_in_use",
    "transmit", "transmit_stop", "receive", "receive_stop", "success",
)


def label(index, labels):
    return labels[index] if index < len(labels) else f"unknown_{index}"


def parse(frame):
    if len(frame) != 19 or frame[:4] != b"\x00\x83\x7f\x01":
        raise RuntimeError(f"Expected OM6626B NFC diagnostics, received {frame.hex(' ')}")
    return {
        "operation": {0: "read", 1: "write"}.get(frame[4], frame[4]),
        "stage": label(frame[5], NFC_STAGES),
        "block": frame[6],
        "i2c_phase": label(frame[7], I2C_PHASES),
        "scl_high_at_entry": bool(frame[8] & 1),
        "sda_high_at_entry": bool(frame[8] & 2),
        "gpio19_high_at_entry": bool(frame[8] & 4),
        "i2c_status": f"{frame[9]:#04x}",
        "i2c_control": f"{frame[10]:#04x}",
        "i2c_raw_interrupts": f"{int.from_bytes(frame[11:13], 'little'):#06x}",
        "i2c_abort_source": f"{int.from_bytes(frame[13:15], 'little'):#06x}",
        "capability_container": frame[15:19].hex(" "),
    }


async def diagnose(args):
    target = args.device.casefold()

    def matches(device, advertisement):
        return UUID in advertisement.service_uuids and target in {
            item.casefold() for item in (device.address, device.name, advertisement.local_name) if item
        }

    device = await BleakScanner.find_device_by_filter(matches, timeout=20)
    if not device:
        raise RuntimeError(f"Couldn't find {args.device}. Disconnect Toolbox before scanning.")
    replies = asyncio.Queue()
    async with BleakClient(device, timeout=12) as client:
        await client.start_notify(UUID, lambda _, frame: replies.put_nowait(bytes(frame)))
        command = b"\x00\x83\x7f" if args.last else b"\x00\x83\x7f\x01"
        await client.write_gatt_char(UUID, command, response=True)
        async with asyncio.timeout(7):
            while True:
                frame = await replies.get()
                if len(frame) >= 2 and frame[1] == 0x83:
                    return parse(frame)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="OD-ZKC21B", help="Advertised name or BLE address")
    parser.add_argument("--last", action="store_true", help="Read the last NFC result instead of probing")
    try:
        print(json.dumps(asyncio.run(diagnose(parser.parse_args())), indent=2))
    except (RuntimeError, TimeoutError, OSError) as exc:
        parser.exit(1, f"NFC diagnostics: {exc}\n")


if __name__ == "__main__":
    main()
