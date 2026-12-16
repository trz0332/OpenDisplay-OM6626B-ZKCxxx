#!/usr/bin/env python3
"""Hardware smoke test for the OpenDisplay HA integration (no Home Assistant).

Runs the integration's real protocol/client/image code against a live tag over
plain bleak, so the wire behaviour can be verified before installing Home
Assistant.  Usage:

    python tools/hardware_smoke.py --skip-page          # scan, read, time, LED
    python tools/hardware_smoke.py --address AA:BB:CC:DD:EE:FF --pattern
    python tools/hardware_smoke.py --pattern            # + upload a 4-colour card

The picture is only uploaded with ``--pattern`` (or ``--upload``), so a tag that
is being used as a picture frame is not overwritten by accident.
"""

from __future__ import annotations

import argparse
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
import io
from pathlib import Path
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _bootstrap_integration_import() -> None:
    """Import the protocol/client layer without bootstrapping Home Assistant.

    ``custom_components/opendisplay_zk/__init__.py`` pulls in Home Assistant; the
    pure modules underneath only need ``HomeAssistantError`` as a base class.
    Registering an empty package plus that one symbol keeps this tool runnable on
    a machine without Home Assistant installed.
    """
    for name, path in (
        ("custom_components", ROOT / "custom_components"),
        ("custom_components.opendisplay_zk", ROOT / "custom_components" / "opendisplay_zk"),
    ):
        if name in sys.modules:
            continue
        module = types.ModuleType(name)
        module.__path__ = [str(path)]  # type: ignore[attr-defined]
        sys.modules[name] = module
    try:
        from homeassistant.exceptions import HomeAssistantError  # noqa: F401
    except Exception:  # noqa: BLE001 - Home Assistant is optional for this tool
        exceptions = types.ModuleType("homeassistant.exceptions")

        class HomeAssistantError(Exception):
            def __init__(
                self,
                *args: object,
                translation_domain: str | None = None,
                translation_key: str | None = None,
                translation_placeholders: dict[str, object] | None = None,
            ) -> None:
                super().__init__(*args)
                self.translation_key = translation_key

        exceptions.HomeAssistantError = HomeAssistantError  # type: ignore[attr-defined]
        sys.modules.setdefault("homeassistant", types.ModuleType("homeassistant"))
        sys.modules["homeassistant.exceptions"] = exceptions


_bootstrap_integration_import()

from bleak import BleakClient, BleakScanner  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from custom_components.opendisplay_zk import protocol as od  # noqa: E402
from custom_components.opendisplay_zk.client import OpenDisplayClient  # noqa: E402
from custom_components.opendisplay_zk.errors import OpenDisplayError  # noqa: E402
from custom_components.opendisplay_zk.imaging import PALETTE, prepare_frame  # noqa: E402
from custom_components.opendisplay_zk.text_render import render_text_frame  # noqa: E402

OPEN_ATTEMPTS = 3
RETRY_DELAY_S = 0.6


class BleakTransport:
    """Minimal bleak transport matching the client's Transport protocol."""

    def __init__(
        self, client: BleakClient, characteristic, queue: asyncio.Queue[bytes]
    ) -> None:
        self._client = client
        self._characteristic = characteristic
        self._queue = queue

    async def send(self, frame: bytes) -> None:
        await self._client.write_gatt_char(
            self._characteristic, frame, response=True
        )

    async def recv(self, timeout: float) -> bytes:
        return await asyncio.wait_for(self._queue.get(), timeout)


class TagConnection:
    """Discovers the tag once, then opens short-lived connections on demand."""

    def __init__(self, address: str, device=None) -> None:
        self.address = address.upper()
        self.device = device

    async def async_device(self):
        if self.device is None:
            devices = await BleakScanner.discover(timeout=8.0, return_adv=True)
            for found_address, (device, _adv) in devices.items():
                if found_address.upper() == self.address:
                    self.device = device
        return self.device

    @asynccontextmanager
    async def factory(self):
        """Async context manager matching ``OpenDisplayClient``'s transport."""
        client = characteristic = None
        queue: asyncio.Queue[bytes] = asyncio.Queue()

        for attempt in range(OPEN_ATTEMPTS):
            device = await self.async_device()
            if device is None:
                raise SystemExit(f"error: {self.address} is not advertising")
            client = BleakClient(device, timeout=20.0)

            def _on_notify(_char, data: bytearray) -> None:
                queue.put_nowait(bytes(data))

            try:
                await client.connect()
                for service in client.services:
                    if service.uuid.lower() != od.SERVICE_UUID:
                        continue
                    for candidate in service.characteristics:
                        if candidate.uuid.lower() == od.CHARACTERISTIC_UUID:
                            characteristic = candidate
                if characteristic is None:
                    raise SystemExit("error: 0x2446 characteristic not found")
                await client.start_notify(characteristic, _on_notify)
                break
            except (OSError, EOFError) as err:
                try:
                    await client.disconnect()
                except Exception:  # noqa: BLE001
                    pass
                if attempt + 1 >= OPEN_ATTEMPTS:
                    raise SystemExit(f"error: cannot open a session: {err}") from err
                await asyncio.sleep(RETRY_DELAY_S)

        assert client is not None and characteristic is not None
        try:
            yield BleakTransport(client, characteristic, queue)
        finally:
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass


async def discover(wanted: str | None, wanted_name: str | None = None):
    """Return (name, address, BLEDevice) for the requested or first OD-* tag."""
    devices = await BleakScanner.discover(timeout=8.0, return_adv=True)
    candidates = [
        (adv.local_name or dev.name or "", addr, dev)
        for addr, (dev, adv) in devices.items()
        if (adv.local_name or dev.name or "").upper().startswith("OD-")
    ]
    if wanted_name is not None:
        for name, addr, device in candidates:
            if name.upper().startswith(wanted_name.upper()):
                print(f"found {name} ({addr})")
                return name, addr, device
        raise SystemExit(f"error: no tag named {wanted_name!r} is advertising")
    if wanted is not None:
        for name, addr, device in candidates:
            if addr.upper() == wanted.upper():
                print(f"found {name} ({addr})")
                return name, addr, device
        raise SystemExit(f"error: {wanted} is not advertising")
    if not candidates:
        raise SystemExit("error: no OD-* tag found")
    name, address, device = sorted(candidates, key=lambda item: item[1])[0]
    print(f"found {name} ({address})")
    return name, address, device


def test_card(model: od.Model) -> bytes:
    """Black/white/yellow/red quadrants plus a diagonal, at panel size."""
    image = Image.new("RGB", (model.width, model.height), PALETTE[1])
    draw = ImageDraw.Draw(image)
    half_w, half_h = model.width // 2, model.height // 2
    draw.rectangle((0, 0, half_w, half_h), fill=PALETTE[0])
    draw.rectangle((half_w, 0, model.width, half_h), fill=PALETTE[2])
    draw.rectangle((half_w, half_h, model.width, model.height), fill=PALETTE[3])
    draw.line((0, model.height, model.width, 0), fill=PALETTE[0], width=2)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return prepare_frame(buffer.getvalue(), model, fit="stretch", dither="none")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--address")
    parser.add_argument("--name", help="match the advertised name prefix")
    parser.add_argument("--upload", action="store_true", help="upload a test card")
    parser.add_argument("--pattern", action="store_true", help="alias of --upload")
    parser.add_argument(
        "--text",
        help="render this text instead of the test card (use \\n for line breaks)",
    )
    parser.add_argument("--font", help="font file for --text (e.g. a CJK .ttf)")
    parser.add_argument("--font-size", type=int, default=40)
    parser.add_argument("--ink", default="black", choices=["black", "white", "red", "yellow"])
    parser.add_argument("--orientation", default="landscape", choices=["landscape", "portrait"])
    parser.add_argument("--skip-page", action="store_true")
    args = parser.parse_args()

    name, address, device = await discover(args.address, args.name)
    model = od.model_from_name(name) or od.MODEL_21
    if od.model_from_name(name) is None:
        print(f'warning: cannot tell the model from {name!r}; assuming 2.13"')

    print(f"model: {model.board} ({model.width}x{model.height}, {model.image_bytes} B)")
    connection = TagConnection(address, device)
    client = OpenDisplayClient(None, address, model, connection.factory)

    info = await client.async_read_info()
    print(f"firmware: {info.firmware} sha={info.firmware.sha}")
    print(
        "msd: company=0x{:04X} temp={}C battery={}".format(
            info.msd.company_id,
            info.msd.chip_temperature_c,
            info.msd.battery_voltage_v,
        )
    )
    if info.ident is not None:
        print(
            f"ident: {info.ident.width}x{info.ident.height} "
            f"panel_ic=0x{info.ident.panel_ic:04X}"
        )
        if (info.ident.width, info.ident.height) != (model.width, model.height):
            print("warning: configured model does not match the panel geometry")

    moment = datetime.now()
    print(f"sync time: {moment:%Y-%m-%d %H:%M:%S}")
    await client.async_sync_time(moment)

    if not args.skip_page:
        # Each page switch repaints the whole panel and emits no completion
        # notification, so wait long enough for the refresh to end before the
        # next command (otherwise the following command aborts the repaint).
        print("page -> calendar (refresh ~20 s)")
        await client.async_set_page("calendar", sync_time=datetime.now())
        await asyncio.sleep(22)
        print("page -> home / boot page (refresh ~20 s)")
        await client.async_set_page("home")
        await asyncio.sleep(22)
        print("page -> image")
        await client.async_set_page("image")
        await asyncio.sleep(22)

    print("LED red (brightness 16)")
    try:
        await client.async_set_led(od.led_pattern((255, 0, 0), 16, delay_100ms=0))
        await asyncio.sleep(1.0)
        await client.async_stop_led()
    except OpenDisplayError as err:
        # The firmware refuses LED commands while the panel refreshes.
        print(f"LED skipped: {err.translation_key} (panel busy)")

    if args.text:
        frame, layout = render_text_frame(
            args.text.replace("\\n", "\n"),
            model,
            font=args.font,
            font_size=args.font_size,
            ink=args.ink,
            orientation=args.orientation,
        )
        print(
            f"text: {layout.line_count} lines, font size {layout.font_size}, "
            f"font {layout.font or 'built-in'}"
        )
        print(f"upload {len(frame)} bytes (panel refresh takes 15-30 s) ...")
        await client.async_upload(frame, ensure_image_mode=True)
        print("upload done")
    elif args.upload or args.pattern:
        frame = test_card(model)
        print(f"upload {len(frame)} bytes (panel refresh takes 15-30 s) ...")
        await client.async_upload(frame, ensure_image_mode=True)
        print("upload done")

    print("OK")


if __name__ == "__main__":
    asyncio.run(main())
