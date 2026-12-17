"""Runtime state for one OpenDisplay tag.

Owns the BLE client, the last known device state, the last transmitted frame
and the availability tracking driven by BLE advertisements.  Entities read from
here and subscribe to :data:`SIGNAL_STATE_UPDATED`.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from pathlib import Path
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.event import async_track_time_interval
import homeassistant.util.dt as dt_util

from . import protocol as od
from .client import DeviceInfo, OpenDisplayClient, OtaReport, UploadReport
from .const import (
    CONF_FONT_PATH,
    CONF_LED_BRIGHTNESS,
    CONF_LED_COLOR,
    CONF_MODEL,
    CONF_TIME_SYNC_HOURS,
    DEFAULT_FONT_SIZE,
    DEFAULT_LED_BRIGHTNESS,
    DEFAULT_LED_COLOR,
    DEFAULT_LINE_SPACING,
    DEFAULT_TIME_SYNC_HOURS,
    DOMAIN,
    MODEL_AUTO,
    SETUP_TIMEOUT,
    UPLOAD_ORDER,
)
from .errors import DeviceBusyError, OpenDisplayError, ProtocolError
from .imaging import frame_to_preview_jpeg, prepare_frame
from .text_render import TextLayout, render_text_frame

_LOGGER = logging.getLogger(__name__)

FRAME_STORAGE_DIR = ".storage/opendisplay_zk"


@dataclass
class OpenDisplayState:
    """Everything the entities can report about the tag."""

    available: bool = False
    firmware: od.FirmwareVersion | None = None
    battery_voltage_mv: int | None = None
    rssi: int | None = None
    page: str | None = None
    led_on: bool = False
    led_color: tuple[int, int, int] | None = None
    led_brightness: int | None = None
    last_time_sync: datetime | None = None
    last_upload: datetime | None = None
    upload_progress: float | None = None
    last_error: str | None = None
    # Layout of the most recent text upload (font, size, lines).
    last_text: TextLayout | None = field(default=None, repr=False)
    # Wire order of the most recent upload (START/DATA/END/PAGE/REFRESH).
    last_upload_report: UploadReport | None = field(default=None, repr=False)
    # Populated at setup, kept for diagnostics.
    info: DeviceInfo | None = field(default=None, repr=False)


class OpenDisplayRuntime:
    """Per config entry runtime."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.address = str(entry.unique_id).upper()
        self.model = self._resolve_model(entry)
        self.client = OpenDisplayClient(hass, self.address, self.model)
        self.state = OpenDisplayState()
        self._frame: bytes | None = None
        self._preview: bytes | None = None
        self._listeners: set[Callable[[], None]] = set()
        self._unsubscribers: list[Callable[[], None]] = []
        self._periodic_sync: Callable[[], None] | None = None
        self._startup_task: asyncio.Task[None] | None = None

    # -- configuration ----------------------------------------------------
    @staticmethod
    def _resolve_model(entry: ConfigEntry) -> od.Model:
        """Pick the panel model from the options, data or the advertised name."""
        option = entry.options.get(CONF_MODEL)
        if option and option != MODEL_AUTO:
            model = od.model_from_key(option)
            if model is not None:
                return model
        if option == MODEL_AUTO:
            # Explicit "auto": trust the advertised name over a stored key.
            for source in (entry.data.get("name"), entry.title):
                model = od.model_from_name(source)
                if model is not None:
                    return model
        for key in (entry.data.get(CONF_MODEL), option):
            if key and key != MODEL_AUTO:
                model = od.model_from_key(key)
                if model is not None:
                    return model
        for source in (entry.data.get("name"), entry.title):
            model = od.model_from_name(source)
            if model is not None:
                return model
        # Unknown (e.g. the older compact "ODxxxxxx" name): the 2.13" board is
        # by far the most common and the user can override it in the options.
        return od.MODEL_21

    @property
    def time_sync_hours(self) -> int:
        """Configured automatic clock calibration interval (0 disables it)."""
        value = self.entry.options.get(CONF_TIME_SYNC_HOURS, DEFAULT_TIME_SYNC_HOURS)
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return DEFAULT_TIME_SYNC_HOURS

    @property
    def led_color(self) -> tuple[int, int, int]:
        """Default LED colour used by the light entity."""
        stored = self.entry.options.get(CONF_LED_COLOR)
        if isinstance(stored, (list, tuple)) and len(stored) == 3:
            try:
                return (int(stored[0]), int(stored[1]), int(stored[2]))
            except (TypeError, ValueError):
                pass
        return DEFAULT_LED_COLOR

    @property
    def led_brightness(self) -> int:
        """Default LED brightness (1..16)."""
        value = self.entry.options.get(CONF_LED_BRIGHTNESS, DEFAULT_LED_BRIGHTNESS)
        try:
            return max(1, min(16, int(value)))
        except (TypeError, ValueError):
            return DEFAULT_LED_BRIGHTNESS

    @property
    def font_path(self) -> str | None:
        """Configured font file for the text renderer, if any."""
        value = self.entry.options.get(CONF_FONT_PATH)
        return str(value) if value else None

    # -- listeners --------------------------------------------------------
    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Register a state listener and return the unsubscribe callable."""
        self._listeners.add(listener)

        @callback
        def _remove() -> None:
            self._listeners.discard(listener)

        return _remove

    @callback
    def async_notify(self) -> None:
        """Push the current state to every entity."""
        for listener in list(self._listeners):
            listener()

    # -- lifecycle --------------------------------------------------------
    async def async_setup(self) -> None:
        """Restore the last frame, interrogate the tag, then track advertisements."""
        await self._async_load_frame()

        info = await self._async_interrogate()
        self.state.info = info
        self.state.firmware = info.firmware
        self.state.battery_voltage_mv = info.msd.battery_voltage_mv
        if self.state.battery_voltage_mv is None:
            # The scan-response MSD can be stale/empty at the exact instant of
            # setup.  A connection makes the firmware take a fresh sample after
            # ~2 s; if the first read had no battery, read once more inside one
            # session so the sensor starts with a value.
            try:
                msd = await self.client.async_read_msd(settle_s=3.0)
            except (OpenDisplayError, TimeoutError) as err:
                _LOGGER.debug(
                    "%s: initial battery retry failed: %s",
                    self.address,
                    err,
                )
            else:
                self.state.battery_voltage_mv = msd.battery_voltage_mv
        self.state.available = True
        if (
            info.ident is not None
            and (info.ident.width, info.ident.height)
            != (self.model.width, self.model.height)
        ):
            _LOGGER.warning(
                "%s: firmware reports a %sx%s panel but %s (%sx%s) is configured; "
                "check the model option",
                self.address,
                info.ident.width,
                info.ident.height,
                self.model.board,
                self.model.width,
                self.model.height,
            )

        _LOGGER.info(
            "%s: OpenDisplay ZK ready (%s, upload order: %s)",
            self.address,
            self.model.board,
            UPLOAD_ORDER,
        )

        # Registered only after a successful interrogation so a failed setup
        # (ConfigEntryNotReady -> retry) does not leak callbacks.
        self._unsubscribers.append(
            bluetooth.async_register_callback(
                self.hass,
                self._async_on_advertisement,
                BluetoothCallbackMatcher(address=self.address),
                # The firmware puts the MSD in the scan response, so passive
                # scanning never sees the battery field.  Active scanning asks
                # for the scan response and keeps the voltage sensor fresh.
                BluetoothScanningMode.ACTIVE,
            )
        )
        self._unsubscribers.append(
            bluetooth.async_track_unavailable(
                self.hass, self._async_on_unavailable, self.address, connectable=True
            )
        )

    async def _async_interrogate(self) -> DeviceInfo:
        """Read version/MSD/identity, translating failures to ConfigEntryNotReady."""
        try:
            async with asyncio.timeout(SETUP_TIMEOUT):
                return await self.client.async_read_info()
        except OpenDisplayError as err:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key=err.translation_key,
                translation_placeholders={"address": self.address},
            ) from err
        except TimeoutError as err:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key="response_timeout",
                translation_placeholders={"address": self.address},
            ) from err

    async def async_start(self) -> None:
        """Start the periodic clock calibration and one startup sync."""
        hours = self.time_sync_hours
        if hours:
            self._periodic_sync = async_track_time_interval(
                self.hass,
                self._async_handle_periodic_sync,
                timedelta(hours=hours),
                name=f"{DOMAIN} clock calibration {self.address}",
            )
        self._startup_task = self.hass.async_create_background_task(
            self._async_startup_sync(), f"{DOMAIN} startup sync {self.address}"
        )

    @callback
    def async_stop(self) -> None:
        """Release timers, background work and BLE tracking."""
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()
        if self._periodic_sync is not None:
            self._periodic_sync()
            self._periodic_sync = None
        if self._startup_task is not None and not self._startup_task.done():
            self._startup_task.cancel()
            self._startup_task = None

    async def _async_startup_sync(self) -> None:
        """Calibrate the clock shortly after Home Assistant starts."""
        await asyncio.sleep(2)
        try:
            await self.async_sync_time()
        except OpenDisplayError as err:
            _LOGGER.debug(
                "%s: startup clock calibration skipped (%s)", self.address, err
            )

    async def _async_handle_periodic_sync(self, _now: datetime) -> None:
        """Periodic clock calibration callback."""
        try:
            await self.async_sync_time()
        except OpenDisplayError as err:
            _LOGGER.debug(
                "%s: periodic clock calibration skipped (%s)", self.address, err
            )

    # -- advertisement tracking -------------------------------------------
    @callback
    def _async_on_advertisement(
        self, service_info: BluetoothServiceInfoBleak, _change: BluetoothChange
    ) -> None:
        """Mark the tag available and refresh the signal strength."""
        changed = False
        if not self.state.available:
            self.state.available = True
            changed = True
        if service_info.rssi and service_info.rssi != self.state.rssi:
            self.state.rssi = service_info.rssi
            changed = True
        payload = service_info.manufacturer_data.get(od.COMPANY_ID)
        if payload is not None:
            try:
                msd = od.parse_msd_advertisement(payload)
            except ValueError as err:
                _LOGGER.debug(
                    "%s: ignoring unparsable MSD advertisement: %s",
                    self.address,
                    err,
                )
            else:
                if (
                    msd.battery_voltage_mv is not None
                    and msd.battery_voltage_mv != self.state.battery_voltage_mv
                ):
                    self.state.battery_voltage_mv = msd.battery_voltage_mv
                    changed = True
        if changed:
            self.async_notify()

    @callback
    def _async_on_unavailable(self, _info: BluetoothServiceInfoBleak) -> None:
        """Mark the tag unavailable once it stops advertising."""
        if self.state.available:
            self.state.available = False
            self.async_notify()

    # -- frame persistence ------------------------------------------------
    @property
    def _frame_path(self) -> Path:
        safe_address = self.address.replace(":", "").lower()
        return Path(self.hass.config.path(FRAME_STORAGE_DIR, f"{safe_address}.frame"))

    async def _async_load_frame(self) -> None:
        """Restore the last transmitted frame so the image entity survives restarts."""
        path = self._frame_path
        if not await self.hass.async_add_executor_job(path.is_file):
            return
        try:
            data = await self.hass.async_add_executor_job(path.read_bytes)
        except OSError:
            return
        if len(data) != self.model.image_bytes:
            _LOGGER.debug(
                "%s: ignoring stored frame of %s bytes (model expects %s)",
                self.address,
                len(data),
                self.model.image_bytes,
            )
            return
        self._frame = data
        self._preview = None

    async def _async_store_frame(self, frame: bytes) -> None:
        """Persist the frame next to the other Home Assistant storage."""
        path = self._frame_path

        def _write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(frame)

        try:
            await self.hass.async_add_executor_job(_write)
        except OSError as err:  # pragma: no cover - disk problems only
            _LOGGER.debug("%s: could not persist frame: %s", self.address, err)

    @property
    def has_frame(self) -> bool:
        """Whether a frame has been transmitted (or restored) by this entry."""
        return self._frame is not None

    @property
    def frame(self) -> bytes | None:
        """The last transmitted host frame."""
        return self._frame

    def preview_jpeg(self) -> bytes | None:
        """JPEG preview of the last frame, as the panel shows it."""
        if self._frame is None:
            return None
        if self._preview is None:
            self._preview = frame_to_preview_jpeg(self._frame, self.model)
        return self._preview

    # -- operations -------------------------------------------------------
    async def async_sync_time(self, moment: datetime | None = None) -> datetime:
        """Calibrate the tag clock."""
        self.state.last_error = None
        try:
            synced = await self.client.async_sync_time(moment)
        except OpenDisplayError as err:
            self.state.last_error = err.translation_key
            self.async_notify()
            raise
        self.state.last_time_sync = synced
        self.async_notify()
        return synced

    async def async_set_page(self, page: str) -> None:
        """Switch the displayed page (the calendar is clock-calibrated first)."""
        self.state.last_error = None
        moment = dt_util.now() if page == "calendar" else None
        try:
            await self.client.async_set_page(page, sync_time=moment)
        except OpenDisplayError as err:
            self.state.last_error = err.translation_key
            self.async_notify()
            raise
        self.state.page = page
        if moment is not None:
            self.state.last_time_sync = moment
        self.async_notify()

    async def async_ota(self, image: bytes) -> OtaReport:
        """Upload an OTA application image; the tag reboots into the bootloader."""
        self.state.last_error = None
        try:
            report = await self.client.async_ota(image)
        except OpenDisplayError as err:
            self.state.last_error = err.translation_key
            self.async_notify()
            raise
        self.async_notify()
        return report

    async def async_upload_frame(
        self, frame: bytes, *, ensure_image_mode: bool = True
    ) -> None:
        """Stream a prepared frame and update the state afterwards."""
        self.state.last_error = None
        self.state.upload_progress = 0.0
        self.async_notify()
        last_reported = 0.0

        @callback
        def _on_progress(fraction: float) -> None:
            nonlocal last_reported
            # ~1 % steps would spam the dispatcher; 5 % is smooth enough.
            if fraction - last_reported < 0.05 and fraction < 1.0:
                return
            last_reported = fraction
            self.state.upload_progress = fraction
            self.async_notify()

        try:
            report = await self.client.async_upload(
                frame,
                ensure_image_mode=ensure_image_mode,
                on_progress=_on_progress,
            )
        except OpenDisplayError as err:
            self.state.last_error = err.translation_key
            self.state.upload_progress = None
            self.async_notify()
            raise
        self.state.last_upload_report = report
        self._frame = frame
        self._preview = None
        self.state.page = "image"
        self.state.last_upload = dt_util.now()
        self.state.upload_progress = None
        self.async_notify()
        await self._async_store_frame(frame)

    async def async_upload_image(
        self,
        data: bytes,
        *,
        fit: str = "contain",
        rotation: int = 0,
        dither: str = "floyd-steinberg",
        invert: bool = False,
        switch_to_image: bool = False,
    ) -> None:
        """Convert image bytes and upload the resulting frame."""
        frame = await self.hass.async_add_executor_job(
            _prepare, data, self.model, fit, rotation, dither, invert
        )
        await self.async_upload_frame(
            frame, ensure_image_mode=self._needs_image_mode(switch_to_image)
        )

    async def async_upload_text(
        self,
        text: str,
        *,
        font: str | None = None,
        font_size: int = DEFAULT_FONT_SIZE,
        bold: bool = False,
        ink: str = "black",
        background: str = "auto",
        align: str = "center",
        valign: str = "middle",
        orientation: str = "landscape",
        line_spacing: float = DEFAULT_LINE_SPACING,
        switch_to_image: bool = False,
    ) -> TextLayout:
        """Render ``text`` into a frame and upload it; returns the layout used."""
        result: tuple[bytes, TextLayout] = await self.hass.async_add_executor_job(
            _render_text,
            text,
            self.model,
            font or self.font_path,
            font_size,
            bold,
            ink,
            background,
            align,
            valign,
            orientation,
            line_spacing,
        )
        frame, layout = result
        self.state.last_text = layout
        _LOGGER.debug(
            "%s: text frame: %s lines, font size %s, font %s",
            self.address,
            layout.line_count,
            layout.font_size,
            layout.font or "built-in",
        )
        await self.async_upload_frame(
            frame, ensure_image_mode=self._needs_image_mode(switch_to_image)
        )
        return layout

    def _needs_image_mode(self, requested: bool) -> bool:
        """Whether the page mode has to be reset to picture after the upload.

        The firmware is in picture mode from boot and only leaves it when a page
        command is sent, so every upload after the first one can skip the extra
        ``0x00A2 0`` (which restarts the refresh, costing about a second).
        """
        return requested and self.state.page != "image"

    async def async_set_led(
        self,
        rgb: tuple[int, int, int],
        brightness: int,
        *,
        blink: bool = False,
        repeats: int = 0xFF,
    ) -> None:
        """Light the LED (steady by default, or blinking)."""
        pattern = od.led_pattern(
            rgb,
            brightness,
            flashes=15,
            delay_100ms=3 if blink else 0,
            repeats=repeats,
        )
        self.state.last_error = None
        try:
            await self.client.async_set_led(pattern)
        except ProtocolError as err:
            # 0x0073 is only refused while the panel is refreshing or a transfer
            # is running; surface that as "busy" instead of a generic NACK.
            self.state.last_error = "led_busy"
            self.async_notify()
            raise DeviceBusyError("led_busy") from err
        self.state.led_on = True
        self.state.led_color = rgb
        self.state.led_brightness = max(1, min(16, int(brightness)))
        self.async_notify()

    async def async_led_off(self) -> None:
        """Stop the LED pattern."""
        await self.client.async_stop_led()
        self.state.led_on = False
        self.async_notify()

    async def async_clear_image(self) -> None:
        """Erase the image stored in flash (2.13" only)."""
        await self.client.async_clear_image()
        self._frame = None
        self._preview = None
        self.async_notify()
        frame_path = self._frame_path
        if await self.hass.async_add_executor_job(frame_path.is_file):
            try:
                await self.hass.async_add_executor_job(frame_path.unlink)
            except OSError:  # pragma: no cover
                pass

    async def async_reboot(self) -> None:
        """Reboot the tag."""
        await self.client.async_reboot()

    # -- diagnostics ------------------------------------------------------
    def as_diagnostics(self) -> dict[str, Any]:
        """Return a JSON serialisable snapshot for the diagnostics platform."""
        info = self.state.info
        return {
            "address": self.address,
            "model": self.model.key,
            "board": self.model.board,
            "panel": self.model.panel_name,
            "firmware": str(self.state.firmware) if self.state.firmware else None,
            "firmware_sha": self.state.firmware.sha if self.state.firmware else None,
            "rssi": self.state.rssi,
            "available": self.state.available,
            "page": self.state.page,
            "led_on": self.state.led_on,
            "last_time_sync": _iso(self.state.last_time_sync),
            "last_upload": _iso(self.state.last_upload),
            "last_error": self.state.last_error,
            "has_frame": self.has_frame,
            "last_upload_sequence": None
            if self.state.last_upload_report is None
            else self.state.last_upload_report.sequence_text,
            "last_text": None
            if self.state.last_text is None
            else {
                "font": self.state.last_text.font,
                "font_size": self.state.last_text.font_size,
                "lines": list(self.state.last_text.lines),
            },
            "time_sync_hours": self.time_sync_hours,
            "upload_order": UPLOAD_ORDER,
            "ident": None
            if info is None or info.ident is None
            else {
                "width": info.ident.width,
                "height": info.ident.height,
                "panel_ic": info.ident.panel_ic,
                "color_scheme": info.ident.color_scheme,
            },
            "msd": None
            if info is None
            else {
                "battery_voltage_v": None
                if self.state.battery_voltage_mv is None
                else self.state.battery_voltage_mv / 1000,
                "chip_temperature_c": info.msd.chip_temperature_c,
                "reboot_flag": info.msd.reboot_flag,
            },
        }


def _prepare(
    data: bytes, model: od.Model, fit: str, rotation: int, dither: str, invert: bool
) -> bytes:
    """Executor helper: decode, fit, quantise and pack an image."""
    return prepare_frame(
        data, model, fit=fit, rotation=rotation, dither=dither, invert=invert
    )


def _render_text(
    text: str,
    model: od.Model,
    font: str | None,
    font_size: int,
    bold: bool,
    ink: str,
    background: str,
    align: str,
    valign: str,
    orientation: str,
    line_spacing: float,
) -> tuple[bytes, TextLayout]:
    """Executor helper: render text into a frame."""
    return render_text_frame(
        text,
        model,
        font=font,
        font_size=font_size,
        bold=bold,
        ink=ink,
        background=background,
        align=align,
        valign=valign,
        orientation=orientation,
        line_spacing=line_spacing,
    )


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment is not None else None
