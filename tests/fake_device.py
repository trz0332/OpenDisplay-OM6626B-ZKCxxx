"""An in-memory model of the OM6626B OpenDisplay firmware.

The simulator mirrors ``targets/om6626/src/protocol.c`` closely enough to drive
the Home Assistant client without hardware: the same opcodes, the same ACK/NACK
frames, the same "panel busy" rules for image START and LED, and the same
delayed refresh notification after an upload.

It is used by ``tests/test_client.py`` to verify frame sequencing (chunk size,
busy retries, refresh wait, clock payload) end to end.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from custom_components.opendisplay_zk import protocol as od


class FakeTransport:
    """One GATT connection to the simulated tag."""

    def __init__(self, device: "FakeDevice") -> None:
        self.device = device
        self.queue: asyncio.Queue[bytes] = asyncio.Queue()

    async def send(self, frame: bytes) -> None:
        self.device.sent.append(frame)
        self.device.handle(frame, self.queue)

    async def recv(self, timeout: float) -> bytes:
        return await asyncio.wait_for(self.queue.get(), timeout)


class FakeDevice:
    """Behavioural model of the firmware."""

    def __init__(
        self,
        model: od.Model = od.MODEL_21,
        *,
        major: int = 0,
        minor: int = 1,
        patch: int = 21,
        sha: str = "0123456789ab",
        refresh_delay: float = 0.02,
        page_refresh_delay: float = 0.0,
    ) -> None:
        self.model = model
        self.major = major
        self.minor = minor
        self.patch = patch
        self.sha = sha
        self.refresh_delay = refresh_delay
        # Page switches refresh the panel without any completion notification;
        # 0 keeps the tests fast while still exercising the START retry.
        self.page_refresh_delay = page_refresh_delay
        self.refresh_returns_timeout = False
        self.image = bytearray(b"\x55" * model.image_bytes)
        self.image_valid = False
        self.stored_image: bytes | None = None
        self.mode = od.PAGE_IMAGE
        self.time_raw: bytes | None = None
        self.wall_clock: datetime | None = None
        self.led_pattern: bytes | None = None
        self.led_running = False
        self.sent: list[bytes] = []
        self.busy_until = 0.0
        self.rebooted = False
        self.transfer: bytearray | None = None
        self._refreshing = False

    # -- helpers ---------------------------------------------------------
    @property
    def loop(self) -> asyncio.AbstractEventLoop:
        return asyncio.get_running_loop()

    def busy(self) -> bool:
        return self.loop.time() < self.busy_until

    def _start_refresh(
        self,
        notify: asyncio.Queue[bytes] | None,
        duration: float | None = None,
    ) -> None:
        self.busy_until = self.loop.time() + (0.05 if duration is None else duration)
        self._refreshing = True
        if notify is not None:
            self.loop.call_later(self.refresh_delay, self._finish_refresh, notify)

    def _finish_refresh(self, notify: asyncio.Queue[bytes]) -> None:
        self._refreshing = False
        opcode = (
            od.RESP_REFRESH_TIMEOUT
            if self.refresh_returns_timeout
            else od.RESP_REFRESH_SUCCESS
        )
        notify.put_nowait(bytes((od.RESP_ACK, opcode)))

    def transport_factory(self):
        """Return a factory suitable for ``OpenDisplayClient``."""

        @asynccontextmanager
        async def factory() -> AsyncIterator[FakeTransport]:
            yield FakeTransport(self)

        return factory

    # -- frame handling --------------------------------------------------
    def handle(self, frame: bytes, notify: asyncio.Queue[bytes]) -> None:
        opcode = int.from_bytes(frame[0:2], "big")
        payload = frame[2:]

        if opcode == od.CMD_FIRMWARE_VERSION:
            sha = self.sha.encode("ascii")
            notify.put_nowait(
                bytes((od.RESP_ACK, 0x43, self.major, self.minor, len(sha)))
                + sha
                + bytes((self.patch,))
            )
            return
        if opcode == od.CMD_READ_MSD:
            msd = (
                od.COMPANY_ID.to_bytes(2, "little")
                + bytes(11)
                + bytes((25, 0, 0x02))
            )
            notify.put_nowait(bytes((od.RESP_ACK, 0x44)) + msd)
            return
        if opcode == od.CMD_READ_IDENT:
            notify.put_nowait(
                bytes((od.RESP_ACK, 0x46, 3, 0x80, 1))
                + (0x1B).to_bytes(2, "little")
                + self.model.width.to_bytes(2, "little")
                + self.model.height.to_bytes(2, "little")
                + bytes((0x05,))
            )
            return
        if opcode == od.CMD_DIRECT_WRITE_START:
            if self.busy():
                notify.put_nowait(bytes((od.RESP_NACK, 0x70)))
                return
            self.transfer = bytearray()
            notify.put_nowait(bytes((od.RESP_ACK, 0x70)))
            return
        if opcode == od.CMD_DIRECT_WRITE_DATA:
            if self.transfer is None or not payload or len(payload) > 230:
                self.transfer = None
                notify.put_nowait(bytes((od.RESP_NACK, 0x71)))
                return
            self.transfer.extend(payload)
            notify.put_nowait(bytes((od.RESP_ACK, 0x71)))
            return
        if opcode == od.CMD_DIRECT_WRITE_END:
            if (
                self.transfer is None
                or len(self.transfer) != self.model.image_bytes
                or len(payload) not in (1, 5)
            ):
                self.transfer = None
                notify.put_nowait(bytes((od.RESP_NACK, 0x72)))
                return
            self.image = bytearray(self.transfer)
            self.image_valid = True
            # The firmware parks the page mode back on the picture in
            # begin_refresh(): an upload *is* the picture page, even when the
            # client never sends 0x00A2 0.
            self.mode = od.PAGE_IMAGE
            if self.model.has_image_store:
                self.stored_image = bytes(self.transfer)
            self.transfer = None
            notify.put_nowait(bytes((od.RESP_ACK, 0x72)))
            self._start_refresh(notify)
            return
        if opcode == od.CMD_LED_ACTIVATE:
            if self.busy() or self.transfer is not None or len(payload) != 13:
                notify.put_nowait(bytes((od.RESP_NACK, 0x73)))
                return
            self.led_pattern = bytes(payload[1:])
            self.led_running = bytes(payload[1:])[0] & 0x0F != 0
            notify.put_nowait(bytes((od.RESP_ACK, 0x73)))
            return
        if opcode == od.CMD_LED_STOP:
            self.led_running = False
            self.led_pattern = None
            notify.put_nowait(bytes((od.RESP_ACK, 0x75)))
            return
        if opcode == od.CMD_SET_TIME:
            if len(payload) != 10:
                notify.put_nowait(bytes((od.RESP_NACK, 0xA0)))
                return
            self.time_raw = bytes(payload)
            self.wall_clock = self._decode_time(payload)
            notify.put_nowait(bytes((od.RESP_ACK, 0xA0)))
            return
        if opcode == od.CMD_SET_PAGE:
            if len(payload) != 1 or payload[0] > od.PAGE_HOME:
                notify.put_nowait(bytes((od.RESP_NACK, 0xA2)))
                return
            mode = payload[0]
            notify.put_nowait(bytes((od.RESP_ACK, 0xA2)))
            # 0x00A2 always parks the page mode, the home/boot page included.
            self.mode = mode
            self._start_refresh(None, self.page_refresh_delay)
            return
        if opcode == od.CMD_CLEAR_IMAGE:
            if not self.model.has_image_store:
                notify.put_nowait(bytes((od.RESP_NACK, 0xA5)))
                return
            self.stored_image = None
            self.image_valid = False
            notify.put_nowait(bytes((od.RESP_ACK, 0xA5)))
            return
        if opcode == od.CMD_REBOOT:
            self.rebooted = True
            return
        notify.put_nowait(bytes((od.RESP_NACK, opcode & 0xFF)))

    @staticmethod
    def _decode_time(raw: bytes) -> datetime:
        year = int.from_bytes(raw[0:2], "little")
        return datetime(year, raw[2], raw[3], raw[4], raw[5], raw[6])
