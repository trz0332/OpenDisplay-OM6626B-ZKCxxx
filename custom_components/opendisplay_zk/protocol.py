"""OpenDisplay wire protocol for the OM6626B (ZKONG ESL) firmware.

This module is deliberately free of Home Assistant imports so it can be unit
tested and reused from scripts.  Every value below was taken from the firmware
in ``OpenDisplay-OM6626B/`` (``include/opendisplay_protocol.h``,
``include/opendisplay_structs.h`` and ``targets/om6626/src/protocol.c``).

Wire framing
------------
Request   (host -> device): ``[cmd_hi][cmd_lo][payload...]``
Response  (device -> host): ``[status][cmd_lo][data...]``

``status`` is ``0x00`` ACK, ``0xFF`` NACK, ``0xFE`` auth-required.  The echo is
the LOW byte of the command (``0x00A0`` -> ``0xA0``).

Implemented by this firmware
----------------------------
``0x000F`` reboot, ``0x0040`` config read, ``0x0043`` firmware version,
``0x0044`` MSD read, ``0x0046`` read ident, ``0x0050`` authenticate (no key),
``0x0073`` LED activate, ``0x0075`` LED stop, ``0x0070/0x0071/0x0072`` direct
image write, ``0x0080/0x0081/0x0082`` pipe write (unused here),
``0x00A0`` vendor set-time (10 byte CTS), ``0x00A2`` vendor page mode,
``0x00A5`` vendor clear stored image.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final

# ---------------------------------------------------------------------------
# GATT
# ---------------------------------------------------------------------------
# The firmware uses one service and one characteristic, both with the 16-bit
# UUID 0x2446 (the company id).  The characteristic carries every request and
# all notifications; there is no separate "data" characteristic.
SERVICE_UUID: Final = "00002446-0000-1000-8000-00805f9b34fb"
CHARACTERISTIC_UUID: Final = SERVICE_UUID
COMPANY_ID: Final = 0x2446  # also the MSD company id, 9286 decimal

# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
CMD_REBOOT: Final = 0x000F
CMD_CONFIG_READ: Final = 0x0040
CMD_FIRMWARE_VERSION: Final = 0x0043
CMD_READ_MSD: Final = 0x0044
CMD_READ_IDENT: Final = 0x0046
CMD_AUTHENTICATE: Final = 0x0050
CMD_DIRECT_WRITE_START: Final = 0x0070
CMD_DIRECT_WRITE_DATA: Final = 0x0071
CMD_DIRECT_WRITE_END: Final = 0x0072
CMD_LED_ACTIVATE: Final = 0x0073
CMD_LED_STOP: Final = 0x0075
CMD_PIPE_WRITE_START: Final = 0x0080
CMD_PIPE_WRITE_DATA: Final = 0x0081
CMD_PIPE_WRITE_END: Final = 0x0082

# Vendor extensions of this port.
CMD_SET_TIME: Final = 0x00A0
CMD_SET_PAGE: Final = 0x00A2
CMD_CLEAR_IMAGE: Final = 0x00A5
CMD_OTA_BEGIN: Final = 0x00B0
CMD_OTA_DATA: Final = 0x00B1
CMD_OTA_END: Final = 0x00B2
CMD_OTA_ABORT: Final = 0x00B3
CMD_OTA_BEGIN_SHORT: Final = 0x00B4
CMD_OTA_SHA_PART: Final = 0x00B5

# OTA images are linked for the bootloader's application slot.  The firmware
# checks these vectors again before accepting the image, so a bootloader/SWD
# combined image is rejected here instead of being uploaded by mistake.
OTA_APP_BASE: Final = 0x00414000
OTA_APP_SIZE: Final = 0x0003E000

# Responses / status bytes.
RESP_ACK: Final = 0x00
RESP_NACK: Final = 0xFF
RESP_AUTH_REQUIRED: Final = 0xFE
RESP_REFRESH_SUCCESS: Final = 0x73
RESP_REFRESH_TIMEOUT: Final = 0x74

# ---------------------------------------------------------------------------
# Page modes (vendor command 0x00A2)
# ---------------------------------------------------------------------------
PAGE_IMAGE: Final = 0
PAGE_CALENDAR: Final = 1
PAGE_RULER: Final = 2
PAGE_HOME: Final = 3

PAGE_NAMES: Final[dict[int, str]] = {
    PAGE_IMAGE: "image",
    PAGE_CALENDAR: "calendar",
    PAGE_RULER: "ruler",
    PAGE_HOME: "home",
}
PAGE_MODES: Final[dict[str, int]] = {name: mode for mode, name in PAGE_NAMES.items()}

# ---------------------------------------------------------------------------
# Transfer budget
# ---------------------------------------------------------------------------
# The firmware accepts at most 230 data bytes per 0x71 frame and at most 200
# bytes in a 0x70 START payload; the GATT MTU negotiated by Home Assistant's
# proxies yields a 244 byte value.  200 keeps ~40 ms of headroom per write and
# matches the reference web client (toolbox/index.html).
CHUNK_SIZE: Final = 200
MAX_DIRECT_DATA: Final = 230

# The firmware disconnects a session that makes no transmit progress for 3 s,
# and a full panel refresh takes 15-30 s, so the refresh wait must be generous.
REFRESH_TIMEOUT_S: Final = 120.0


class Model:
    """Static description of a supported panel."""

    __slots__ = (
        "key",
        "board",
        "width",
        "height",
        "name_prefix",
        "has_image_store",
    )

    def __init__(
        self,
        key: str,
        board: str,
        width: int,
        height: int,
        name_prefix: str,
        has_image_store: bool,
    ) -> None:
        self.key = key
        self.board = board
        self.width = width
        self.height = height
        self.name_prefix = name_prefix
        self.has_image_store = has_image_store

    # A host frame is width*height pixels at 2 bpp, rows packed continuously.
    @property
    def image_bytes(self) -> int:
        """Size of one host image frame in bytes."""
        return (self.width * self.height + 3) // 4

    @property
    def preview_size(self) -> tuple[int, int]:
        """(width, height) of the panel as seen upright (landscape for 2.13")."""
        if self.key == MODEL_21.key:
            return self.height, self.width
        return self.width, self.height

    @property
    def panel_name(self) -> str:
        """Human readable panel description."""
        inches = "2.13" if self.key == MODEL_21.key else "4.2"
        return f'{inches}" {self.width}x{self.height} 4-colour'

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Model({self.key!r}, {self.board!r})"


MODEL_21: Final = Model("21", "ZKC21B-NAE4", 122, 250, "OD-21BNE4-", True)
MODEL_42: Final = Model("42", "ZKC42B-NE4", 400, 300, "OD-42BNE4-", False)
MODELS: Final[dict[str, Model]] = {MODEL_21.key: MODEL_21, MODEL_42.key: MODEL_42}


def model_from_key(key: str | None) -> Model | None:
    """Return the model for a stored key ("21"/"42"), or None if unknown."""
    if key is None:
        return None
    return MODELS.get(str(key))


def model_from_name(name: str | None) -> Model | None:
    """Infer the model from the advertised BLE name (``OD-21BNE4-XXXXXX``)."""
    if not name:
        return None
    upper = name.upper()
    for model in MODELS.values():
        if upper.startswith(model.name_prefix):
            return model
    # Tolerate the older compact ``ODXXXXXX`` name: the panel cannot be told
    # apart then, so the caller has to fall back to the configured model.
    return None


# ---------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------
def frame(opcode: int, payload: bytes = b"") -> bytes:
    """Build a request frame."""
    if not 0 <= opcode <= 0xFFFF:
        raise ValueError(f"opcode out of range: {opcode!r}")
    return opcode.to_bytes(2, "big") + bytes(payload)


@dataclass(frozen=True)
class Response:
    """A parsed device -> host frame."""

    status: int
    opcode: int
    data: bytes

    @property
    def ok(self) -> bool:
        """True for an ACK."""
        return self.status == RESP_ACK

    @property
    def auth_required(self) -> bool:
        """True when the firmware asked for an authenticated session."""
        return self.status == RESP_AUTH_REQUIRED


def parse_response(raw: bytes | bytearray) -> Response | None:
    """Parse a notification, or None when it is too short to be a frame."""
    data = bytes(raw)
    if len(data) < 2:
        return None
    return Response(status=data[0], opcode=data[1], data=data[2:])


# ---------------------------------------------------------------------------
# Payload helpers
# ---------------------------------------------------------------------------
def time_payload(moment: datetime) -> bytes:
    """Build the 10-byte CTS payload of vendor command 0x00A0.

    Layout (little endian year, then plain bytes)::

        [0..1] year  [2] month  [3] day  [4] hour  [5] minute  [6] second
        [7] weekday  [8] reserved  [9] reserved

    The firmware only reads bytes 0..6 and validates the ranges.
    """
    return (
        moment.year.to_bytes(2, "little")
        + bytes(
            (
                moment.month,
                moment.day,
                moment.hour,
                moment.minute,
                moment.second,
                # Python: Monday = 0, the wire uses Sunday = 0 like JavaScript.
                (moment.weekday() + 1) % 7,
                0,
                0,
            )
        )
    )


def page_payload(page: str, mode: int | None = None) -> bytes:
    """Validate a page name and return the single payload byte."""
    if mode is None:
        try:
            mode = PAGE_MODES[page]
        except KeyError as err:  # pragma: no cover - guarded by the select entity
            raise ValueError(f"unknown page: {page!r}") from err
    if mode not in PAGE_NAMES:
        raise ValueError(f"unknown page mode: {mode!r}")
    return bytes((mode,))


def encode_led_color(rgb: tuple[int, int, int]) -> int:
    """Pack an 8-bit RGB colour into the firmware's 3/3/2 bit LED byte."""
    red, green, blue = rgb
    r = max(0, min(255, int(red))) * 7 // 255
    g = max(0, min(255, int(green))) * 7 // 255
    b = max(0, min(255, int(blue))) * 3 // 255
    return ((r & 0x07) << 5) | ((g & 0x07) << 2) | (b & 0x03)


@dataclass(frozen=True)
class LedPattern:
    """The 12-byte flash program of ``CMD_LED_ACTIVATE`` (0x0073).

    ``loopX_delay_count`` packs ``delay_x100ms << 4 | count`` where count is the
    number of 10 ms flashes per group.  ``group_repeats`` is stored as
    ``repeats - 1`` and ``0xFF`` means "repeat forever".

    The panel LED is a single RGB channel set, so a "solid" colour is expressed
    as a long run of 10 ms flashes with no gap (firmware clamps the gap to 1 ms).
    """

    mode_brightness: int
    color1: int = 0
    loop1: int = 0
    inter1: int = 0
    color2: int = 0
    loop2: int = 0
    inter2: int = 0
    color3: int = 0
    loop3: int = 0
    inter3: int = 0
    group_repeats: int = 0
    reserved: int = 0

    def to_bytes(self) -> bytes:
        """Serialize to the 12-byte wire layout."""
        return bytes(
            (
                self.mode_brightness & 0xFF,
                self.color1 & 0xFF,
                self.loop1 & 0xFF,
                self.inter1 & 0xFF,
                self.color2 & 0xFF,
                self.loop2 & 0xFF,
                self.inter2 & 0xFF,
                self.color3 & 0xFF,
                self.loop3 & 0xFF,
                self.inter3 & 0xFF,
                self.group_repeats & 0xFF,
                self.reserved & 0xFF,
            )
        )


def led_pattern(
    rgb: tuple[int, int, int],
    brightness: int = 8,
    *,
    flashes: int = 15,
    delay_100ms: int = 0,
    repeats: int = 0xFF,
) -> LedPattern:
    """Build a one-stage flash pattern.

    ``repeats=0xFF`` keeps the pattern running until ``CMD_LED_STOP``.
    ``delay_100ms=0`` spaces the 10 ms flashes 1 ms apart, which reads as solid;
    3 (300 ms) reads as a blink.
    """
    level = max(1, min(16, int(brightness)))
    count = max(0, min(15, int(flashes)))
    delay = max(0, min(15, int(delay_100ms)))
    return LedPattern(
        mode_brightness=((level - 1) << 4) | 0x01,
        color1=encode_led_color(rgb),
        loop1=(delay << 4) | count,
        group_repeats=max(0, min(255, int(repeats))),
    )


def led_off_pattern() -> LedPattern:
    """A pattern that turns the LED off (mode nibble 0)."""
    return LedPattern(mode_brightness=0x00, group_repeats=0x00)


# ---------------------------------------------------------------------------
# Response payload parsers
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FirmwareVersion:
    """``CMD_FIRMWARE_VERSION`` (0x0043) reply."""

    major: int
    minor: int
    patch: int
    sha: str

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    @property
    def full(self) -> str:
        """Version plus build fingerprint, for the device registry."""
        return f"{self} ({self.sha})" if self.sha else str(self)


def parse_firmware_version(data: bytes) -> FirmwareVersion:
    """Parse the payload after ``[status][0x43]``.

    Layout: ``[major][minor][shaLen][sha...][patch]?`` -- the patch byte was
    added later and must default to 0 when absent.
    """
    if len(data) < 4:
        raise ValueError(f"firmware version payload too short: {data.hex()}")
    major, minor, sha_len = data[0], data[1], data[2]
    sha_end = 3 + sha_len
    if len(data) < sha_end:
        raise ValueError(f"firmware version sha truncated: {data.hex()}")
    sha = data[3:sha_end].decode("ascii", errors="replace")
    patch = data[sha_end] if len(data) > sha_end else 0
    return FirmwareVersion(major=major, minor=minor, patch=patch, sha=sha)


@dataclass(frozen=True)
class MsdAdvertisement:
    """``CMD_READ_MSD`` (0x0044) reply / manufacturer advertisement data."""

    company_id: int
    chip_temperature: int
    battery_voltage_mv: int | None
    reboot_flag: bool
    encryption_enabled: bool
    raw: bytes

    @property
    def battery_voltage_v(self) -> float | None:
        """Battery voltage in volts, or None when the firmware reports unknown."""
        if self.battery_voltage_mv is None:
            return None
        return self.battery_voltage_mv / 1000

    @property
    def chip_temperature_c(self) -> int:
        """Signed MCU temperature in degrees Celsius."""
        return self.chip_temperature - 256 if self.chip_temperature > 127 else self.chip_temperature


def parse_msd(data: bytes) -> MsdAdvertisement:
    """Parse the 16-byte MSD record.

    Layout: ``company_id:2 LE, dynamic[11], chip_temperature, voltage_low,
    status``.  ``status`` bit 0 is the high bit of a 10-bit voltage in 10 mV
    units; 0 means the firmware has no valid sample yet.
    """
    if len(data) < 16:
        raise ValueError(f"MSD payload too short: {data.hex()}")
    company_id = int.from_bytes(data[0:2], "little")
    temperature = data[13]
    voltage_low = data[14]
    status = data[15]
    voltage_10mv = voltage_low | (((status & 0x01) << 8))
    return MsdAdvertisement(
        company_id=company_id,
        chip_temperature=temperature,
        battery_voltage_mv=voltage_10mv * 10 if voltage_10mv else None,
        reboot_flag=bool(status & 0x02),
        encryption_enabled=bool(status & 0x08),
        raw=bytes(data[:16]),
    )


def parse_msd_advertisement(
    payload: bytes, company_id: int = COMPANY_ID
) -> MsdAdvertisement:
    """Parse the manufacturer-data payload (the company id is stripped).

    Bleak/Home Assistant expose manufacturer data as
    ``{company_id: bytes_without_company_id}``, while the command reply and
    :func:`parse_msd` include the two-byte company id.
    """
    if len(payload) != 14:
        raise ValueError(f"MSD advertisement payload must be 14 bytes: {payload.hex()}")
    return parse_msd(company_id.to_bytes(2, "little") + payload)


@dataclass(frozen=True)
class Ident:
    """``CMD_READ_IDENT`` (0x0046) reply."""

    protocol_minor: int
    fw_target: int
    display_count: int
    panel_ic: int
    width: int
    height: int
    color_scheme: int


def parse_ident(data: bytes) -> Ident:
    """Parse the identity reply."""
    if len(data) < 10:
        raise ValueError(f"ident payload too short: {data.hex()}")
    return Ident(
        protocol_minor=data[0],
        fw_target=data[1],
        display_count=data[2],
        panel_ic=int.from_bytes(data[3:5], "little"),
        width=int.from_bytes(data[5:7], "little"),
        height=int.from_bytes(data[7:9], "little"),
        color_scheme=data[9],
    )
