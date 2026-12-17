"""Wire-protocol tests: values must match the OM6626B firmware exactly."""

from __future__ import annotations

from datetime import datetime

import pytest

from custom_components.opendisplay_zk import protocol as od


# ---------------------------------------------------------------------------
# Framing
# ---------------------------------------------------------------------------
def test_frame_is_big_endian_opcode_without_payload() -> None:
    assert od.frame(od.CMD_SET_TIME) == b"\x00\xa0"
    assert od.frame(od.CMD_DIRECT_WRITE_START) == b"\x00\x70"


def test_frame_appends_payload() -> None:
    assert od.frame(od.CMD_SET_PAGE, b"\x03") == b"\x00\xa2\x03"


def test_frame_rejects_out_of_range_opcode() -> None:
    with pytest.raises(ValueError):
        od.frame(0x10000)


def test_parse_response() -> None:
    response = od.parse_response(b"\x00\xa2")
    assert response is not None
    assert response.ok
    assert response.opcode == 0xA2
    assert response.data == b""

    nack = od.parse_response(b"\xff\x70")
    assert nack is not None and not nack.ok

    assert od.parse_response(b"\x00") is None


# ---------------------------------------------------------------------------
# Clock calibration payload (vendor 0x00A0, 10-byte CTS)
# ---------------------------------------------------------------------------
def test_time_payload_layout() -> None:
    moment = datetime(2026, 12, 12, 21, 30, 45)
    payload = od.time_payload(moment)
    assert len(payload) == 10
    assert payload[:2] == (2026).to_bytes(2, "little")
    assert payload[2:7] == bytes((12, 12, 21, 30, 45))
    # 2026-12-12 is a Saturday: JavaScript getDay() = 6.
    assert payload[7] == 6
    assert payload[8:] == b"\x00\x00"


def test_time_payload_sunday_is_zero() -> None:
    assert od.time_payload(datetime(2026, 12, 13, 0, 0, 0))[7] == 0


def test_time_payload_monday_is_one() -> None:
    assert od.time_payload(datetime(2026, 12, 14, 0, 0, 0))[7] == 1


# ---------------------------------------------------------------------------
# Pages (vendor 0x00A2)
# ---------------------------------------------------------------------------
def test_page_modes_match_firmware() -> None:
    assert od.PAGE_MODES == {"image": 0, "calendar": 1, "ruler": 2, "home": 3}
    assert od.page_payload("image") == b"\x00"
    assert od.page_payload("calendar") == b"\x01"
    assert od.page_payload("ruler") == b"\x02"
    assert od.page_payload("home") == b"\x03"


def test_page_payload_rejects_unknown_page() -> None:
    with pytest.raises(ValueError):
        od.page_payload("nope")


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
def test_model_geometry_matches_firmware() -> None:
    assert od.MODEL_21.image_bytes == 7625  # 122*250/4
    assert od.MODEL_21.preview_size == (250, 122)
    assert od.MODEL_21.has_image_store is True

    assert od.MODEL_42.image_bytes == 30000  # 400*300/4
    assert od.MODEL_42.preview_size == (400, 300)
    assert od.MODEL_42.has_image_store is False


def test_model_from_name() -> None:
    assert od.model_from_name("OD-21BNE4-D5D040") is od.MODEL_21
    assert od.model_from_name("od-42bne4-ab12cd") is od.MODEL_42
    assert od.model_from_name("ODC7F607") is None
    assert od.model_from_name(None) is None


def test_model_from_key() -> None:
    assert od.model_from_key("42") is od.MODEL_42
    assert od.model_from_key("21") is od.MODEL_21
    assert od.model_from_key("auto") is None


# ---------------------------------------------------------------------------
# Firmware version (0x0043)
# ---------------------------------------------------------------------------
def test_parse_firmware_version_with_patch() -> None:
    payload = bytes((0, 1, 12)) + b"0123456789ab" + bytes((21,))
    version = od.parse_firmware_version(payload)
    assert version.major == 0
    assert version.minor == 1
    assert version.patch == 21
    assert version.sha == "0123456789ab"
    assert str(version) == "0.1.21"
    assert version.full == "0.1.21 (0123456789ab)"


def test_parse_firmware_version_without_patch() -> None:
    payload = bytes((0, 1, 4)) + b"abcd"
    assert od.parse_firmware_version(payload).patch == 0


def test_parse_firmware_version_rejects_truncated_sha() -> None:
    with pytest.raises(ValueError):
        od.parse_firmware_version(bytes((0, 1, 12)) + b"short")


# ---------------------------------------------------------------------------
# Manufacturer data (0x0044)
# ---------------------------------------------------------------------------
def test_parse_msd_battery_unknown() -> None:
    raw = od.COMPANY_ID.to_bytes(2, "little") + bytes(11) + bytes((25, 0, 0x02))
    msd = od.parse_msd(raw)
    assert msd.company_id == 0x2446
    assert msd.battery_voltage_mv is None
    assert msd.reboot_flag is True
    assert msd.encryption_enabled is False

def test_parse_msd_battery_10bit() -> None:
    # status bit0 is the 9th bit of the 10-bit voltage (10 mV units).
    raw = od.COMPANY_ID.to_bytes(2, "little") + bytes(11) + bytes((25, 0x2C, 0x01))
    msd = od.parse_msd(raw)
    assert msd.battery_voltage_mv == (0x12C) * 10
    assert msd.battery_voltage_v == pytest.approx(3.0)


def test_parse_msd_advertisement_payload() -> None:
    payload = bytes(11) + bytes((25, 0x2C, 0x01))
    msd = od.parse_msd_advertisement(payload)
    assert msd.company_id == od.COMPANY_ID
    assert msd.battery_voltage_mv == 0x12C * 10


def test_parse_msd_advertisement_requires_14_bytes() -> None:
    with pytest.raises(ValueError):
        od.parse_msd_advertisement(bytes(13))


# ---------------------------------------------------------------------------
# Identity (0x0046)
# ---------------------------------------------------------------------------
def test_parse_ident() -> None:
    payload = (
        bytes((3, 0x80, 1))
        + (0x1B).to_bytes(2, "little")
        + (122).to_bytes(2, "little")
        + (250).to_bytes(2, "little")
        + bytes((5,))
    )
    ident = od.parse_ident(payload)
    assert ident.protocol_minor == 3
    assert ident.fw_target == 0x80
    assert ident.display_count == 1
    assert ident.panel_ic == 0x1B
    assert (ident.width, ident.height) == (122, 250)
    assert ident.color_scheme == 5


# ---------------------------------------------------------------------------
# LED
# ---------------------------------------------------------------------------
def test_encode_led_color() -> None:
    assert od.encode_led_color((255, 0, 0)) == 0xE0  # 7 << 5
    assert od.encode_led_color((0, 255, 0)) == 0x1C  # 7 << 2
    assert od.encode_led_color((0, 0, 255)) == 0x03
    assert od.encode_led_color((255, 255, 255)) == 0xFF
    assert od.encode_led_color((0, 0, 0)) == 0x00


def test_led_pattern_solid_is_forever() -> None:
    pattern = od.led_pattern((255, 0, 0), brightness=8, flashes=15, delay_100ms=0)
    assert len(pattern.to_bytes()) == 12
    wire = pattern.to_bytes()
    assert wire[0] == ((8 - 1) << 4) | 0x01  # mode 1 = flash, brightness 7
    assert wire[1] == 0xE0  # red
    assert wire[2] == 0x0F  # delay 0, count 15
    assert wire[10] == 0xFF  # repeat forever


def test_led_pattern_blink_spacing() -> None:
    wire = od.led_pattern((0, 255, 0), 16, delay_100ms=3).to_bytes()
    assert wire[0] == 0xF1
    assert wire[2] == 0x3F  # 300 ms spacing, 15 flashes


def test_led_off_pattern() -> None:
    assert od.led_off_pattern().to_bytes()[0] == 0x00
