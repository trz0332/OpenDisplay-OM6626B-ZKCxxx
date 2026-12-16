"""BLE transport for the OpenDisplay integration (Home Assistant + bleak).

Kept in its own module so ``client.py`` and the test suite can run without the
Home Assistant stack: only this file needs bleak, bleak-retry-connector and the
Home Assistant Bluetooth component.

Windows (WinRT) and BLE proxies occasionally abort the notification
subscription when a link is re-established quickly, so opening a session is
retried once before it is reported as a device problem.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import logging
from typing import AsyncIterator

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from . import protocol as od
from .client import Transport
from .const import COMMAND_TIMEOUT, CONNECT_TIMEOUT
from .errors import DeviceUnavailableError, OpenDisplayError

try:  # Home Assistant's preferred client keeps the GATT cache across connects.
    from bleak_retry_connector import BleakClientWithServiceCache as _ClientClass
except ImportError:  # pragma: no cover - newer bleak-retry-connector layouts
    _ClientClass = BleakClient  # type: ignore[assignment,misc]

_LOGGER = logging.getLogger(__name__)

_OPEN_ATTEMPTS = 2
_RETRY_DELAY_S = 0.5


class BleTransport:
    """Transport backed by a connected Bleak client."""

    def __init__(
        self,
        client: BleakClient,
        characteristic: BleakGATTCharacteristic,
        queue: asyncio.Queue[bytes],
    ) -> None:
        self._client = client
        self._characteristic = characteristic
        self._queue = queue

    async def send(self, frame: bytes) -> None:
        """Write one frame with response (the firmware only handles WRITE_REQ)."""
        try:
            async with asyncio.timeout(COMMAND_TIMEOUT):
                await self._client.write_gatt_char(
                    self._characteristic, frame, response=True
                )
        except TimeoutError as err:
            raise DeviceUnavailableError("write_timeout") from err
        except (BleakError, OSError) as err:
            raise DeviceUnavailableError("write_failed", {"error": str(err)}) from err

    async def recv(self, timeout: float) -> bytes:
        """Return the next notification, or raise TimeoutError."""
        return await asyncio.wait_for(self._queue.get(), timeout)


def _find_characteristic(client: BleakClient) -> BleakGATTCharacteristic | None:
    """Locate the 0x2446 characteristic, tolerating short-UUID expansion."""
    services = client.services
    if services is None:  # pragma: no cover - defensive
        return None
    for service in services:
        if service.uuid.lower() != od.SERVICE_UUID:
            continue
        for characteristic in service.characteristics:
            if characteristic.uuid.lower() == od.CHARACTERISTIC_UUID:
                return characteristic
    for characteristic in services.characteristics.values():
        if characteristic.uuid.lower() == od.CHARACTERISTIC_UUID:
            return characteristic
    return None


async def _async_open(
    hass: HomeAssistant, address: str
) -> tuple[BleakClient, BleakGATTCharacteristic, asyncio.Queue[bytes]]:
    """Connect and subscribe to the notification characteristic."""
    ble_device = bluetooth.async_ble_device_from_address(
        hass, address, connectable=True
    )
    if ble_device is None:
        raise DeviceUnavailableError("not_advertising")

    try:
        async with asyncio.timeout(CONNECT_TIMEOUT):
            client = await establish_connection(
                _ClientClass,
                ble_device,
                address,
                max_attempts=3,
                ble_device_callback=lambda: bluetooth.async_ble_device_from_address(
                    hass, address, connectable=True
                ),
            )
    except TimeoutError as err:
        raise DeviceUnavailableError("connect_timeout") from err
    except (BleakError, EOFError, OSError) as err:
        raise DeviceUnavailableError("connect_failed", {"error": str(err)}) from err

    queue: asyncio.Queue[bytes] = asyncio.Queue()

    def _on_notify(_characteristic: BleakGATTCharacteristic, data: bytearray) -> None:
        queue.put_nowait(bytes(data))

    try:
        characteristic = _find_characteristic(client)
        if characteristic is None:
            raise OpenDisplayError("characteristic_not_found")
        await client.start_notify(characteristic, _on_notify)
    except OpenDisplayError:
        with suppress(Exception):
            await client.disconnect()
        raise
    except (BleakError, OSError, TimeoutError) as err:
        with suppress(Exception):
            await client.disconnect()
        raise DeviceUnavailableError("notify_failed", {"error": str(err)}) from err
    return client, characteristic, queue


@asynccontextmanager
async def ha_transport(hass: HomeAssistant, address: str) -> AsyncIterator[Transport]:
    """Open a fresh BLE connection to ``address`` for the duration of a command."""
    last_error: DeviceUnavailableError | None = None
    for attempt in range(_OPEN_ATTEMPTS):
        try:
            client, characteristic, queue = await _async_open(hass, address)
            break
        except DeviceUnavailableError as err:
            last_error = err
            if attempt + 1 >= _OPEN_ATTEMPTS:
                raise
            _LOGGER.debug(
                "%s: retrying BLE session after %s (%s)",
                address,
                err.translation_key,
                err,
            )
            await asyncio.sleep(_RETRY_DELAY_S)
    else:  # pragma: no cover - loop always breaks or raises
        assert last_error is not None
        raise last_error

    try:
        yield BleTransport(client, characteristic, queue)
    finally:
        with suppress(Exception):
            await client.stop_notify(characteristic)
        with suppress(Exception):
            await client.disconnect()
