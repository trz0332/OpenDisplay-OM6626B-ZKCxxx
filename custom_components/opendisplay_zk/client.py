"""Command client for the OM6626B OpenDisplay firmware.

The tag exposes a single GATT service/characteristic (UUID 0x2446).  Every
request is one GATT write-with-response; the firmware answers with one or more
notifications.  A connection is opened per operation (the tag advertises
continuously at 0.5 s), which keeps the single BLE link free for the phone web
UI between Home Assistant commands.

All command sequencing was derived from ``targets/om6626/src/protocol.c``:

* ``0x70`` START is NACKed while the panel is refreshing, so it is retried
  until the panel is idle instead of racing the refresh.
* ``0x71`` DATA accepts at most 230 bytes; 200 is used (also the web client's
  choice) and every frame is acknowledged before the next one is written.  The
  firmware drops writes when its 18-slot notification queue is full, so draining
  the acknowledgements is not optional.
* ``0x72`` END is acknowledged immediately and the panel refresh reports
  ``0x73`` (success) or ``0x74`` (timeout) 15-30 s later.

The module deliberately has no Home Assistant or bleak imports: the BLE
transport lives in ``ble.py`` and is imported lazily, which keeps the protocol
logic unit-testable with an injected fake transport.
"""

from __future__ import annotations

import asyncio
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
import hashlib
import logging
from typing import AsyncIterator, Callable, Protocol

from . import protocol as od
from .const import COMMAND_TIMEOUT
from .errors import DeviceBusyError, OpenDisplayError, ProtocolError

_LOGGER = logging.getLogger(__name__)

# One BLE link per tag.  A process-global lock (not a per-client attribute)
# keeps operations serialized across config entry reloads.
_LOCKS: dict[str, asyncio.Lock] = {}

# Panel refresh takes 15 s on the 2.13" glass and up to ~30 s on 4.2"; when the
# panel is busy the START command is retried this often.
_START_RETRY_S = 1.5

# Image chunks are pipelined: write a few frames, then drain their ACKs.  The
# firmware stops accepting writes once more than `TX_SLOTS - OD_CONFIG_MAX_FRAMES`
# (18 - 15 = 3) notifications are queued, so the window must stay at most 3.  A
# successfull END (0x0072 ACK) proves every byte arrived, because the firmware
# rejects END unless exactly image_bytes were received.
_STREAM_WINDOW = 3


def lock_for(address: str) -> asyncio.Lock:
    """Return the process-wide BLE lock for one tag address."""
    lock = _LOCKS.get(address)
    if lock is None:
        lock = _LOCKS[address] = asyncio.Lock()
    return lock


class Transport(Protocol):
    """Minimal byte transport used by :class:`OpenDisplayClient`."""

    async def send(self, frame: bytes) -> None:
        """Write one request frame."""

    async def recv(self, timeout: float) -> bytes:
        """Return the next notification, or raise TimeoutError."""


TransportFactory = Callable[[], AbstractAsyncContextManager[Transport]]


@dataclass(frozen=True)
class UploadReport:
    """What one upload actually did, in wire order (for logs and diagnostics)."""

    frame_bytes: int
    chunks: int
    stream_seconds: float
    refresh_seconds: float
    total_seconds: float
    page_switched_after_end: bool
    sequence: tuple[str, ...]

    @property
    def sequence_text(self) -> str:
        """Compact one-line form, e.g. ``START → DATA×39 → END → PAGE=0 → REFRESH_OK``."""
        return " → ".join(self.sequence)


@dataclass(frozen=True)
class OtaReport:
    """What one OTA upload did."""

    image_bytes: int
    chunks: int
    seconds: float
    sha256: str


_OTA_CHUNK_SIZE = 200
_OTA_SHORT_CHUNK_SIZE = 14


@dataclass(frozen=True)
class DeviceInfo:
    """Everything read during the setup interrogation."""

    firmware: od.FirmwareVersion
    msd: od.MsdAdvertisement
    ident: od.Ident | None


class _Session:
    """One connected session: request/response with echo matching."""

    def __init__(self, transport: Transport) -> None:
        self.transport = transport

    async def command(
        self,
        opcode: int,
        payload: bytes = b"",
        *,
        timeout: float = COMMAND_TIMEOUT,
        expect_ack: bool = True,
    ) -> od.Response:
        """Send a request and return the matching response frame."""
        await self.transport.send(od.frame(opcode, payload))
        response = await self.wait_for(
            lambda frame: frame.opcode == (opcode & 0xFF), timeout
        )
        if expect_ack and not response.ok:
            raise _nack_error(opcode, response)
        return response

    async def wait_for(
        self, predicate: Callable[[od.Response], bool], timeout: float
    ) -> od.Response:
        """Wait for the first notification matching ``predicate``."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise OpenDisplayError("response_timeout")
            try:
                raw = await self.transport.recv(remaining)
            except TimeoutError as err:
                raise OpenDisplayError("response_timeout") from err
            response = od.parse_response(raw)
            if response is None:
                continue
            if predicate(response):
                return response
            # Anything else is a late notification (e.g. a refresh report from
            # an earlier operation); it carries no information for this request.

    async def send_only(self, opcode: int, payload: bytes = b"") -> None:
        """Write a request that is not acknowledged (reboot)."""
        await self.transport.send(od.frame(opcode, payload))


def _nack_error(opcode: int, response: od.Response) -> OpenDisplayError:
    """Translate a NACK into a typed, translated error."""
    if response.auth_required:
        return OpenDisplayError("auth_required")
    error = response.data[0] if response.data else None
    return ProtocolError(
        "command_rejected",
        {
            "opcode": f"0x{opcode:04X}",
            "error": f"0x{error:02X}" if error is not None else "-",
        },
    )


class OpenDisplayClient:
    """High level operations against one tag."""

    def __init__(
        self,
        hass: object | None,
        address: str,
        model: od.Model,
        transport_factory: TransportFactory | None = None,
    ) -> None:
        self._hass = hass
        self._address = address
        self.model = model
        # Injectable for tests; defaults to a real BLE connection (ble.py).
        self._transport_factory = transport_factory
        self._lock = lock_for(address)

    # -- plumbing ---------------------------------------------------------
    @asynccontextmanager
    async def _session(self) -> AsyncIterator[_Session]:
        factory = self._transport_factory
        async with self._lock:
            if factory is not None:
                async with factory() as transport:
                    yield _Session(transport)
                return

            from .ble import ha_transport  # lazy: keeps this module HA-free

            assert self._hass is not None
            async with ha_transport(self._hass, self._address) as transport:  # type: ignore[arg-type]
                yield _Session(transport)

    # -- read-only --------------------------------------------------------
    async def async_read_info(self) -> DeviceInfo:
        """Read firmware version, MSD and identity in one session."""
        async with self._session() as session:
            version_response = await session.command(od.CMD_FIRMWARE_VERSION)
            firmware = od.parse_firmware_version(version_response.data)

            msd_response = await session.command(od.CMD_READ_MSD)
            msd = od.parse_msd(msd_response.data)

            ident: od.Ident | None = None
            ident_response = await session.command(
                od.CMD_READ_IDENT, expect_ack=False
            )
            if ident_response.ok and ident_response.data:
                try:
                    ident = od.parse_ident(ident_response.data)
                except ValueError:
                    _LOGGER.debug(
                        "%s: unparsable READ_IDENT reply %s",
                        self._address,
                        ident_response.data.hex(),
                    )
            return DeviceInfo(firmware=firmware, msd=msd, ident=ident)

    async def async_read_msd(self, settle_s: float = 0.0) -> od.MsdAdvertisement:
        """Read the MSD, optionally after a connection-triggered VBAT sample.

        The firmware schedules a fresh battery sample about 2 s after a BLE
        connection.  Waiting inside the session lets the caller read that
        sample instead of the value cached before the connection.
        """
        async with self._session() as session:
            if settle_s > 0:
                await asyncio.sleep(settle_s)
            response = await session.command(od.CMD_READ_MSD)
            return od.parse_msd(response.data)

    # -- time / page ------------------------------------------------------
    async def async_sync_time(self, moment: datetime | None = None) -> datetime:
        """Send the current (or given) wall clock to the tag."""
        moment = moment or datetime.now().astimezone()
        async with self._session() as session:
            await session.command(od.CMD_SET_TIME, od.time_payload(moment))
        return moment

    async def async_set_page(
        self, page: str, *, sync_time: datetime | None = None
    ) -> None:
        """Switch the displayed page; calibrate the clock first for the calendar."""
        payload = od.page_payload(page)
        async with self._session() as session:
            if sync_time is not None:
                await session.command(od.CMD_SET_TIME, od.time_payload(sync_time))
            await session.command(od.CMD_SET_PAGE, payload)

    # -- image ------------------------------------------------------------
    async def async_upload(
        self,
        frame: bytes,
        *,
        ensure_image_mode: bool = False,
        on_progress: Callable[[float], None] | None = None,
    ) -> UploadReport:
        """Stream one full frame and wait until the panel finished refreshing."""
        expected = self.model.image_bytes
        if len(frame) != expected:
            raise ValueError(f"frame is {len(frame)} bytes, expected {expected}")

        loop = asyncio.get_running_loop()
        sequence: list[str] = []
        async with self._session() as session:
            started = loop.time()
            # Stream first, switch the page mode afterwards.  Sending 0x00A2 0
            # before the transfer makes the firmware repaint the *stored* image
            # (a full flicker of the old picture) before the new frame is even
            # on its way; after END it repaints the frame we just uploaded, so
            # the user only ever sees the new content.
            await self._async_start_when_idle(session)
            sequence.append("START")

            sent = 0
            total = len(frame)
            while sent < total:
                batch: list[int] = []
                while len(batch) < _STREAM_WINDOW and sent < total:
                    chunk = frame[sent : sent + od.CHUNK_SIZE]
                    await session.transport.send(
                        od.frame(od.CMD_DIRECT_WRITE_DATA, chunk)
                    )
                    sent += len(chunk)
                    batch.append(len(chunk))
                    if on_progress is not None:
                        on_progress(sent / total)
                for _ in batch:
                    response = await session.wait_for(
                        lambda frame: frame.opcode == (od.CMD_DIRECT_WRITE_DATA & 0xFF),
                        COMMAND_TIMEOUT,
                    )
                    if not response.ok:
                        raise _nack_error(od.CMD_DIRECT_WRITE_DATA, response)

            await session.command(od.CMD_DIRECT_WRITE_END, b"\x00", timeout=30.0)
            sequence.append("END")
            stream_seconds = loop.time() - started
            if ensure_image_mode:
                await self._async_ensure_image_mode(session)
                sequence.append("PAGE=0")
            refresh = await session.wait_for(
                lambda response: response.opcode
                in (od.RESP_REFRESH_SUCCESS, od.RESP_REFRESH_TIMEOUT),
                od.REFRESH_TIMEOUT_S,
            )
            if refresh.opcode == od.RESP_REFRESH_TIMEOUT:
                raise ProtocolError("refresh_timeout")
            if not refresh.ok:  # pragma: no cover - defensive
                raise ProtocolError("refresh_failed")

            total_seconds = loop.time() - started
            chunks = -(-total // od.CHUNK_SIZE)
            sequence_entry = f"DATA×{chunks}"
            sequence.insert(1, sequence_entry)
            report = UploadReport(
                frame_bytes=total,
                chunks=chunks,
                stream_seconds=stream_seconds,
                refresh_seconds=total_seconds - stream_seconds,
                total_seconds=total_seconds,
                page_switched_after_end=ensure_image_mode,
                sequence=tuple(sequence + ["REFRESH_OK"]),
            )
            # One line per upload: lets a user prove the wire order from the log.
            _LOGGER.info(
                "%s: upload %d B: %s (stream %.1fs, refresh %.1fs)",
                self._address,
                total,
                report.sequence_text,
                report.stream_seconds,
                report.refresh_seconds,
            )
            return report

    async def async_ota(
        self,
        image: bytes,
        *,
        on_progress: Callable[[float], None] | None = None,
        short_frames: bool = False,
    ) -> OtaReport:
        """Upload an application image to the OTA staging area and reboot.

        ``image`` must be the ``*.ota.bin`` linked for OTA_APP_BASE, not the
        combined bootloader+application image used by SWD flashing.  Set
        ``short_frames`` for BLE hosts (iOS WeChat) whose writes are limited
        to 20 bytes; the firmware must support the 0.2.14 short-frame commands.
        """
        if not 8 <= len(image) <= od.OTA_APP_SIZE:
            raise ValueError(
                f"OTA image is {len(image)} bytes, expected 8..{od.OTA_APP_SIZE}"
            )
        sp = int.from_bytes(image[0:4], "little")
        reset = int.from_bytes(image[4:8], "little")
        if (sp & 7) or not 0x20000000 < sp <= 0x20014000:
            raise ValueError(f"image stack pointer is not in RAM: 0x{sp:08x}")
        if not (reset & 1) or not (
            od.OTA_APP_BASE <= reset - 1 < od.OTA_APP_BASE + len(image)
        ):
            raise ValueError(
                f"image reset vector 0x{reset:08x} is not at OTA_APP_BASE "
                f"0x{od.OTA_APP_BASE:08x} (did you select the combined SWD image?)"
            )

        digest = hashlib.sha256(image).digest()
        chunk_size = _OTA_SHORT_CHUNK_SIZE if short_frames else _OTA_CHUNK_SIZE
        chunks = [
            image[offset:offset + chunk_size]
            for offset in range(0, len(image), chunk_size)
        ]
        loop = asyncio.get_running_loop()
        started = loop.time()
        async with self._session() as session:
            if short_frames:
                await session.command(
                    od.CMD_OTA_BEGIN_SHORT,
                    len(image).to_bytes(4, "little"),
                )
                for part in range(2):
                    await session.command(
                        od.CMD_OTA_SHA_PART,
                        bytes((part,)) + digest[part * 16:(part + 1) * 16],
                    )
            else:
                await session.command(
                    od.CMD_OTA_BEGIN,
                    len(image).to_bytes(4, "little") + digest,
                )
            sent = 0
            for index, chunk in enumerate(chunks):
                await session.command(
                    od.CMD_OTA_DATA,
                    sent.to_bytes(4, "little") + chunk,
                )
                sent += len(chunk)
                if on_progress is not None:
                    on_progress(sent / len(image))
            await session.command(od.CMD_OTA_END)
            # New firmware reboots by itself after a successful END, so this
            # write can race the reset.  Keep sending it for older firmware
            # (0.2.0/0.2.1), but don't turn the expected disconnect into an
            # OTA failure.
            try:
                await session.send_only(od.CMD_REBOOT)
            except Exception:  # noqa: BLE001 - tag may already be resetting
                _LOGGER.debug("%s: reboot write raced the auto-reboot", self._address)
        return OtaReport(
            image_bytes=len(image),
            chunks=len(chunks),
            seconds=loop.time() - started,
            sha256=digest.hex(),
        )

    async def _async_ensure_image_mode(self, session: _Session) -> None:
        """Put the firmware back into picture mode without flashing the old image.

        Only firmware that does not park the page mode itself needs this
        (0.1.21 / 0.1.2 and older): ``cal_set_mode(0)`` repaints the current
        ``image`` buffer, and because this runs after ``0x0072`` that buffer
        already holds the new frame, so the refresh restarts on the new picture
        and the firmware's midnight timer is disarmed.  Newer builds reset the
        mode inside ``begin_refresh()``; they also ignore a repeated
        ``0x00A2 0`` while the panel is busy, so the extra command is merely a
        no-op.  A NACK means the mode could not be changed (the picture itself
        is fine), so it is logged instead of failing the upload.
        """
        response = await session.command(
            od.CMD_SET_PAGE, od.page_payload("image"), expect_ack=False
        )
        if not response.ok:
            _LOGGER.warning(
                "%s: could not switch to picture mode after upload (NACK 0x%02X)",
                self._address,
                response.status,
            )

    async def _async_start_when_idle(self, session: _Session) -> None:
        """Send 0x70, retrying while the panel is still refreshing."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + od.REFRESH_TIMEOUT_S
        while True:
            response = await session.command(
                od.CMD_DIRECT_WRITE_START, expect_ack=False
            )
            if response.ok:
                return
            if loop.time() >= deadline:
                raise DeviceBusyError("panel_busy")
            await asyncio.sleep(_START_RETRY_S)

    async def async_clear_image(self) -> None:
        """Erase the stored image (2.13" only; the 4.2" build NACKs)."""
        async with self._session() as session:
            await session.command(od.CMD_CLEAR_IMAGE)

    # -- LED --------------------------------------------------------------
    async def async_set_led(self, pattern: od.LedPattern) -> None:
        """Start an LED pattern."""
        payload = b"\x00" + pattern.to_bytes()
        async with self._session() as session:
            await session.command(od.CMD_LED_ACTIVATE, payload)

    async def async_stop_led(self) -> None:
        """Stop any running LED pattern."""
        async with self._session() as session:
            await session.command(od.CMD_LED_STOP, b"\x00")

    # -- misc -------------------------------------------------------------
    async def async_reboot(self) -> None:
        """Ask the firmware to reset (the link drops, no acknowledgement)."""
        async with self._session() as session:
            await session.send_only(od.CMD_REBOOT)
