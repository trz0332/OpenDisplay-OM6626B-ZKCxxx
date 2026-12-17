"""End-to-end command sequencing against the simulated firmware."""

from __future__ import annotations

import asyncio
from datetime import datetime

import pytest

from custom_components.opendisplay_zk import protocol as od
from custom_components.opendisplay_zk import client as client_module
from custom_components.opendisplay_zk.client import OpenDisplayClient
from custom_components.opendisplay_zk.errors import DeviceBusyError, ProtocolError

from fake_device import FakeDevice

ADDRESS = "AA:BB:CC:DD:EE:FF"


def _client(device: FakeDevice) -> OpenDisplayClient:
    return OpenDisplayClient(
        None, ADDRESS, device.model, transport_factory=device.transport_factory()
    )


def _opcodes(frames: list[bytes]) -> list[int]:
    return [int.from_bytes(frame[0:2], "big") for frame in frames]


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------
async def test_read_info_parses_version_msd_and_identity() -> None:
    device = FakeDevice(od.MODEL_21)
    info = await _client(device).async_read_info()

    assert str(info.firmware) == "0.1.21"
    assert info.firmware.sha == "0123456789ab"
    assert info.msd.company_id == 0x2446
    assert info.ident is not None
    assert (info.ident.width, info.ident.height) == (122, 250)


async def test_read_msd_returns_the_advertised_battery() -> None:
    device = FakeDevice(od.MODEL_21, battery_mv=3310)
    msd = await _client(device).async_read_msd()
    assert msd.battery_voltage_mv == 3310
    assert msd.battery_voltage_v == pytest.approx(3.31)


# ---------------------------------------------------------------------------
# Clock calibration
# ---------------------------------------------------------------------------
async def test_sync_time_sends_cts_payload() -> None:
    device = FakeDevice()
    moment = datetime(2026, 12, 12, 21, 30, 45)
    returned = await _client(device).async_sync_time(moment)

    assert returned == moment
    assert _opcodes(device.sent) == [od.CMD_SET_TIME]
    assert device.wall_clock == moment
    assert device.time_raw is not None and device.time_raw[7] == 6


# ---------------------------------------------------------------------------
# Page switching
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(("page", "mode"), [("image", 0), ("calendar", 1), ("home", 3), ("ruler", 2)])
async def test_set_page(page: str, mode: int) -> None:
    device = FakeDevice()
    await _client(device).async_set_page(page)
    assert device.sent[-1] == od.frame(od.CMD_SET_PAGE, bytes((mode,)))
    assert device.mode == mode


async def test_set_calendar_calibrates_clock_first() -> None:
    device = FakeDevice()
    moment = datetime(2026, 12, 12, 8, 0, 0)
    await _client(device).async_set_page("calendar", sync_time=moment)

    assert _opcodes(device.sent) == [od.CMD_SET_TIME, od.CMD_SET_PAGE]
    assert device.wall_clock == moment
    assert device.mode == od.PAGE_CALENDAR


# ---------------------------------------------------------------------------
# Image upload
# ---------------------------------------------------------------------------
async def test_upload_streams_200_byte_chunks_and_waits_for_refresh() -> None:
    device = FakeDevice(od.MODEL_21)
    frame = bytes(range(256)) * 30
    frame = frame[: od.MODEL_21.image_bytes]
    progress: list[float] = []

    await _client(device).async_upload(
        frame, ensure_image_mode=True, on_progress=progress.append
    )

    opcodes = _opcodes(device.sent)
    # The frame is streamed first; the page mode is reset *after* END so the
    # firmware never flashes the previous picture before the new one.
    assert opcodes[0] == od.CMD_DIRECT_WRITE_START
    assert opcodes[1] == od.CMD_DIRECT_WRITE_DATA
    end_index = opcodes.index(od.CMD_DIRECT_WRITE_END)
    assert od.CMD_SET_PAGE in opcodes[end_index + 1 :]

    chunks = [f for f in device.sent if int.from_bytes(f[0:2], "big") == od.CMD_DIRECT_WRITE_DATA]
    assert len(chunks) == -(-od.MODEL_21.image_bytes // od.CHUNK_SIZE)  # ceil
    assert all(len(chunk) - 2 <= od.MAX_DIRECT_DATA for chunk in chunks)
    assert sum(len(chunk) - 2 for chunk in chunks) == od.MODEL_21.image_bytes
    assert bytes(device.image) == frame
    assert progress and progress[-1] == 1.0


async def test_upload_4_inch_frame() -> None:
    device = FakeDevice(od.MODEL_42)
    frame = b"\xAA" * od.MODEL_42.image_bytes
    await _client(device).async_upload(frame, ensure_image_mode=False)

    assert bytes(device.image) == frame
    assert od.CMD_SET_PAGE not in _opcodes(device.sent)


async def test_upload_without_image_mode_switch_has_single_refresh() -> None:
    device = FakeDevice()
    await _client(device).async_upload(
        b"\x55" * od.MODEL_21.image_bytes, ensure_image_mode=False
    )
    opcodes = _opcodes(device.sent)
    assert opcodes == [
        od.CMD_DIRECT_WRITE_START,
        *[od.CMD_DIRECT_WRITE_DATA] * len(
            [1 for _ in range(0, od.MODEL_21.image_bytes, od.CHUNK_SIZE)]
        ),
        od.CMD_DIRECT_WRITE_END,
    ]


async def test_upload_retries_while_panel_is_busy() -> None:
    device = FakeDevice()
    device.busy_until = asyncio.get_running_loop().time() + 0.3
    frame = b"\x55" * od.MODEL_21.image_bytes

    await _client(device).async_upload(frame, ensure_image_mode=False)

    starts = [f for f in device.sent if int.from_bytes(f[0:2], "big") == od.CMD_DIRECT_WRITE_START]
    assert len(starts) >= 2  # first one was NACKed, then retried
    assert bytes(device.image) == frame


# ---------------------------------------------------------------------------
# OTA
# ---------------------------------------------------------------------------
def _ota_image(length: int = 72) -> bytes:
    return (
        (0x20001000).to_bytes(4, "little")
        + (0x00414001).to_bytes(4, "little")
        + (bytes(range(256)) * ((length - 8 + 255) // 256))[:length - 8]
    )


async def test_ota_short_frames_fit_ios_twenty_byte_limit() -> None:
    device = FakeDevice()
    image = _ota_image()

    report = await _client(device).async_ota(image, short_frames=True)

    assert report.image_bytes == len(image)
    assert device.ota_image == image
    assert device.rebooted
    opcodes = _opcodes(device.sent)
    assert opcodes[:3] == [
        od.CMD_OTA_BEGIN_SHORT,
        od.CMD_OTA_SHA_PART,
        od.CMD_OTA_SHA_PART,
    ]
    assert all(len(frame) <= 20 for frame in device.sent)
    data = [f for f in device.sent if int.from_bytes(f[0:2], "big") == od.CMD_OTA_DATA]
    assert len(data) == report.chunks
    assert all(len(f) - 6 <= 14 for f in data)


async def test_ota_full_frames_still_supported() -> None:
    device = FakeDevice()
    image = _ota_image(length=520)

    report = await _client(device).async_ota(image)

    assert device.ota_image == image
    assert _opcodes(device.sent)[0] == od.CMD_OTA_BEGIN
    assert len(device.sent[0]) == 38
    assert report.chunks == 3


async def test_upload_gives_up_when_panel_never_idles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(od, "REFRESH_TIMEOUT_S", 0.05)
    monkeypatch.setattr(client_module, "_START_RETRY_S", 0.01)
    device = FakeDevice()
    device.busy_until = asyncio.get_running_loop().time() + 60

    with pytest.raises(DeviceBusyError):
        await _client(device).async_upload(
            b"\x55" * od.MODEL_21.image_bytes, ensure_image_mode=False
        )


async def test_upload_reports_refresh_timeout() -> None:
    device = FakeDevice()
    device.refresh_returns_timeout = True
    with pytest.raises(ProtocolError):
        await _client(device).async_upload(
            b"\x55" * od.MODEL_21.image_bytes, ensure_image_mode=False
        )


async def test_upload_rejects_wrong_frame_size() -> None:
    device = FakeDevice()
    with pytest.raises(ValueError):
        await _client(device).async_upload(b"\x55" * 100)


# ---------------------------------------------------------------------------
# LED
# ---------------------------------------------------------------------------
async def test_led_activate_and_stop() -> None:
    device = FakeDevice()
    client = _client(device)
    pattern = od.led_pattern((0, 0, 255), 12, delay_100ms=0)

    await client.async_set_led(pattern)
    assert device.led_pattern is not None
    assert device.led_pattern[0] == ((12 - 1) << 4) | 1
    assert device.led_pattern[1] == 0x03
    assert device.led_pattern[10] == 0xFF

    await client.async_stop_led()
    assert device.led_pattern is None


async def test_led_rejected_while_panel_busy() -> None:
    device = FakeDevice()
    device.busy_until = asyncio.get_running_loop().time() + 10
    with pytest.raises(ProtocolError):
        await _client(device).async_set_led(od.led_pattern((255, 0, 0)))


# ---------------------------------------------------------------------------
# Stored image
# ---------------------------------------------------------------------------
async def test_clear_image_on_2_13() -> None:
    device = FakeDevice(od.MODEL_21)
    await _client(device).async_upload(
        b"\x55" * od.MODEL_21.image_bytes, ensure_image_mode=False
    )
    assert device.stored_image is not None

    await _client(device).async_clear_image()
    assert device.stored_image is None
    assert device.image_valid is False


async def test_clear_image_nacked_on_4_2() -> None:
    device = FakeDevice(od.MODEL_42)
    with pytest.raises(ProtocolError):
        await _client(device).async_clear_image()


# ---------------------------------------------------------------------------
# Misc
# ---------------------------------------------------------------------------
async def test_reboot_does_not_wait_for_an_ack() -> None:
    device = FakeDevice()
    await _client(device).async_reboot()
    assert device.rebooted is True
    assert _opcodes(device.sent) == [od.CMD_REBOOT]


async def test_upload_report_shows_the_wire_order() -> None:
    """The report is what the log/diagnostics expose: page mode comes last."""
    device = FakeDevice()
    report = await _client(device).async_upload(
        b"\x55" * od.MODEL_21.image_bytes, ensure_image_mode=True
    )
    assert report.sequence[0] == "START"
    assert report.sequence[1] == f"DATA×{report.chunks}"
    assert report.sequence[2:] == ("END", "PAGE=0", "REFRESH_OK")
    assert report.page_switched_after_end is True
    assert report.sequence_text.endswith("END → PAGE=0 → REFRESH_OK")


async def test_upload_report_without_page_switch() -> None:
    device = FakeDevice()
    report = await _client(device).async_upload(
        b"\x55" * od.MODEL_21.image_bytes, ensure_image_mode=False
    )
    assert report.sequence[2:] == ("END", "REFRESH_OK")
    assert "PAGE=0" not in report.sequence_text


def test_page_command_is_opt_in() -> None:
    """Regression guard: the toolbox sends no page command, so neither do we."""
    import inspect

    from custom_components.opendisplay_zk.client import OpenDisplayClient

    signature = inspect.signature(OpenDisplayClient.async_upload)
    assert signature.parameters["ensure_image_mode"].default is False
