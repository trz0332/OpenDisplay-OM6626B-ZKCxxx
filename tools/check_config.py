#!/usr/bin/env python3

import argparse
from binascii import crc_hqx
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
PACKETS = {0x01: 22, 0x02: 22, 0x04: 30, 0x20: 46, 0x21: 22, 0x24: 30, 0x2A: 32}
TARGET = "om6626"


def read_backup(path):
    if path.suffix.lower() == ".bin":
        return path.read_bytes(), None
    backup = json.loads(path.read_text(encoding="utf-8"))
    if backup["format"] != "opendisplay-config-backup" or backup["formatVersion"] != 1:
        raise ValueError("Expected OpenDisplay Toolbox backup format version 1")
    if backup["device"]["name"] != "OD-ZKC21B":
        raise ValueError("Expected device OD-ZKC21B")
    blob = bytes.fromhex(backup["config"])
    if backup["length"] != len(blob):
        raise ValueError("JSON length does not match the binary payload")
    return blob, backup


def little(data, offset, length=2):
    return int.from_bytes(data[offset:offset + length], "little")


def inspect(blob):
    if len(blob) < 5 or little(blob, 0) != len(blob) or blob[2] != 1:
        raise ValueError("Invalid config length or wire version")
    crc = crc_hqx(b"\0\0" + blob[2:-2], 0xFFFF)
    if little(blob, len(blob) - 2) != crc:
        raise ValueError(f"CRC mismatch, expected 0x{crc:04x}")

    body = blob[3:-2]
    packets = {}
    while body:
        if len(body) < 2:
            raise ValueError("Truncated packet header")
        index, kind = body[:2]
        size = PACKETS.get(kind)
        if index != len(packets) or size is None or kind in packets or len(body) < size + 2:
            raise ValueError(f"Invalid, unsupported or duplicate packet {index} (0x{kind:02x})")
        packets[kind], body = body[2:2 + size], body[2 + size:]

    wire_layout = tuple(packets)
    required = (0x01, 0x02, 0x04, 0x20)
    has_led = 0x21 in packets
    has_i2c = 0x24 in packets
    expected = required + ((0x21,) if has_led else ()) + ((0x24, 0x2A) if has_i2c else ())
    if wire_layout != expected:
        raise ValueError("Unexpected configuration packet layout")
    system, maker, power, display = (packets[kind] for kind in required)
    pins = dict(zip(("reset", "busy", "dc", "cs", "mosi", "sclk"),
                    (*display[15:20], display[23])))
    if system[:3] != b"\x0a\x00\x01" or maker[:8] != bytes.fromhex("0000000d22003200"):
        raise ValueError("Unexpected MCU, transport, board revision or preset indices")
    if (display[1] != 1 or little(display, 2) != 1031 or
            tuple(little(display, i) for i in (4, 6, 8, 10)) != (152, 296, 31, 60) or
            display[20:23] != bytes((0, 3, 0x1B)) or
            tuple(pins.values()) != (16, 3, 20, 22, 21, 15)):
        raise ValueError("Display geometry, color, pins or modes do not match ZKC21B-NAE4")
    if power[0] != 1:
        raise ValueError("Expected battery power mode")

    if has_led and packets[0x21] != bytes((0, 0, 4, 18, 17, 0xff, 7)) + bytes(15):
        raise ValueError("Unexpected RGB configuration")
    if has_i2c:
        bus, nfc = packets[0x24], packets[0x2A]
        if (bus[:4] != bytes((0, 1, 0, 1)) or little(bus, 9, 4) != 100_000 or
                bus[14] != 3 or nfc[:4] != bytes((0, 0, 0, 1))):
            raise ValueError("Unexpected I2C bus or NFC configuration")

    return {
        "length": len(blob), "wire_version": blob[2], "crc": f"0x{crc:04x}",
        "packets": [f"0x{kind:02x}" for kind in packets],
        "soc_id": little(system, 0), "board_revision": maker[3],
        "driver_preset": little(maker, 4), "display_preset": little(maker, 6),
        "battery_capacity_mah": little(power, 1, 3) or None,
        "battery_sense_pin": None if power[8] == 0xFF else power[8],
        "display": {
            "panel_id": little(display, 2), "pixels": [152, 296], "active_area_mm": [31, 60],
            "color_scheme": "BWRY", "transmission_flags": "0x1b", "pins": pins,
        },
        "rgb_led": has_led, "i2c_nfc": has_i2c,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, default=ROOT / "config/OD-ZKC21B.json")
    parser.add_argument("--expect", type=Path, help="Compare the payload with a binary captured or emitted by the firmware")
    parser.add_argument("--variant", choices=(0, 1), type=int, help="Require the RGB and NFC layout emitted by this build variant")
    parser.add_argument("--correct-target", type=Path, metavar="OUTPUT", help="Write a new backup with device.target set to om6626")
    args = parser.parse_args()

    try:
        blob, backup = read_backup(args.input)
        report = inspect(blob)
        if args.variant is not None and (not report["rgb_led"] or report["i2c_nfc"] != bool(args.variant)):
            raise ValueError(f"Config does not match build variant I2C={args.variant}")
        if args.expect is not None and blob != args.expect.read_bytes():
            raise ValueError("Payload differs from the reference")
        if args.correct_target is not None:
            if backup is None:
                raise ValueError("Target correction requires a Toolbox JSON backup")
            backup["device"]["target"] = TARGET
            with args.correct_target.open("x", encoding="utf-8") as out:
                json.dump(backup, out, indent=2, ensure_ascii=False)
                out.write("\n")
        if backup is not None:
            if backup["device"]["target"] != TARGET:
                raise ValueError(f"Incorrect device.target {backup['device']['target']!r}; use --correct-target")
            report["device"] = backup["device"]
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Config error: {error}", file=sys.stderr)
        return 1

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
