"""Service handlers for the OpenDisplay integration."""

from __future__ import annotations

import importlib
from pathlib import Path

import aiohttp
from homeassistant.components.media_source import async_resolve_media
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    ColorRGBSelector,
    MediaSelector,
    MediaSelectorConfig,
)
import voluptuous as vol

from .const import DOMAIN
from .errors import OpenDisplayError
from .imaging import DITHER_MODES, FIT_MODES
from .runtime import OpenDisplayRuntime
from .text_render import (
    ALIGNS,
    describe_fonts,
    BACKGROUNDS,
    DEFAULT_FONT_SIZE,
    DEFAULT_LINE_SPACING,
    INKS,
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
    ORIENTATIONS,
    VALIGNS,
)

SERVICE_UPLOAD_IMAGE = "upload_image"
SERVICE_UPLOAD_TEXT = "upload_text"
SERVICE_SET_PAGE = "set_page"
SERVICE_SYNC_TIME = "sync_time"
SERVICE_ACTIVATE_LED = "activate_led"
SERVICE_LIST_FONTS = "list_fonts"
SERVICE_UPLOAD_FIRMWARE = "upload_firmware"

ATTR_IMAGE = "image"
ATTR_TEXT = "text"
ATTR_FONT = "font"
ATTR_FONT_SIZE = "font_size"
ATTR_BOLD = "bold"
ATTR_INK = "ink"
ATTR_BACKGROUND = "background"
ATTR_ALIGN = "align"
ATTR_VALIGN = "valign"
ATTR_ORIENTATION = "orientation"
ATTR_LINE_SPACING = "line_spacing"
ATTR_FIT = "fit"
ATTR_ROTATION = "rotation"
ATTR_DITHER = "dither"
ATTR_INVERT = "invert"
ATTR_SWITCH_PAGE = "switch_page"
ATTR_PAGE = "page"
ATTR_DATETIME = "datetime"
ATTR_MODE = "mode"
ATTR_COLOR = "color"
ATTR_BRIGHTNESS = "brightness"
ATTR_REPEATS = "repeats"
ATTR_PATH = "path"

PAGE_CHOICES = ["image", "calendar", "home", "ruler"]
LED_MODES = ["solid", "blink", "off"]

# Media source domains that must be resolved to a still frame, not a stream.
_SNAPSHOT_DOMAINS = ("camera", "image")

UPLOAD_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_IMAGE): vol.Any(
            cv.url, MediaSelector(MediaSelectorConfig(accept=["image/*"]))
        ),
        vol.Optional(ATTR_FIT, default="contain"): vol.In(FIT_MODES),
        vol.Optional(ATTR_ROTATION, default=0): vol.In([0, 90, 180, 270]),
        vol.Optional(ATTR_DITHER, default="floyd-steinberg"): vol.In(DITHER_MODES),
        vol.Optional(ATTR_INVERT, default=False): cv.boolean,
        vol.Optional(ATTR_SWITCH_PAGE, default=False): cv.boolean,
    }
)

SET_PAGE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_PAGE): vol.In(PAGE_CHOICES),
    }
)

UPLOAD_TEXT_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_TEXT): cv.string,
        vol.Optional(ATTR_FONT): cv.string,
        vol.Optional(ATTR_FONT_SIZE, default=DEFAULT_FONT_SIZE): vol.All(
            vol.Coerce(int), vol.Range(min=MIN_FONT_SIZE, max=MAX_FONT_SIZE)
        ),
        vol.Optional(ATTR_BOLD, default=False): cv.boolean,
        vol.Optional(ATTR_INK, default="black"): vol.In(list(INKS)),
        vol.Optional(ATTR_BACKGROUND, default="auto"): vol.In(list(BACKGROUNDS)),
        vol.Optional(ATTR_ALIGN, default="center"): vol.In(list(ALIGNS)),
        vol.Optional(ATTR_VALIGN, default="middle"): vol.In(list(VALIGNS)),
        vol.Optional(ATTR_ORIENTATION, default="landscape"): vol.In(
            list(ORIENTATIONS)
        ),
        vol.Optional(ATTR_LINE_SPACING, default=DEFAULT_LINE_SPACING): vol.All(
            vol.Coerce(float), vol.Range(min=0.8, max=3.0)
        ),
        vol.Optional(ATTR_SWITCH_PAGE, default=False): cv.boolean,
    }
)

SYNC_TIME_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional(ATTR_DATETIME): cv.datetime,
    }
)

LIST_FONTS_SCHEMA = vol.Schema({vol.Optional(ATTR_TEXT): cv.string})

ACTIVATE_LED_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional(ATTR_MODE, default="solid"): vol.In(LED_MODES),
        vol.Optional(ATTR_COLOR, default=[255, 0, 0]): ColorRGBSelector(),
        vol.Optional(ATTR_BRIGHTNESS, default=8): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=16)
        ),
        vol.Optional(ATTR_REPEATS, default=255): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=255)
        ),
    }
)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration services once."""
    if hass.services.has_service(DOMAIN, SERVICE_UPLOAD_IMAGE):
        return

    async def _async_upload_image(call: ServiceCall) -> None:
        runtime = _async_get_runtime(hass, call.data[ATTR_DEVICE_ID])
        data = await _async_fetch_image(hass, call.data[ATTR_IMAGE])
        await runtime.async_upload_image(
            data,
            fit=call.data[ATTR_FIT],
            rotation=call.data[ATTR_ROTATION],
            dither=call.data[ATTR_DITHER],
            invert=call.data[ATTR_INVERT],
            switch_to_image=call.data[ATTR_SWITCH_PAGE],
        )

    async def _async_upload_text(call: ServiceCall) -> dict[str, object]:
        runtime = _async_get_runtime(hass, call.data[ATTR_DEVICE_ID])
        layout = await runtime.async_upload_text(
            call.data[ATTR_TEXT],
            font=call.data.get(ATTR_FONT) or None,
            font_size=call.data[ATTR_FONT_SIZE],
            bold=call.data[ATTR_BOLD],
            ink=call.data[ATTR_INK],
            background=call.data[ATTR_BACKGROUND],
            align=call.data[ATTR_ALIGN],
            valign=call.data[ATTR_VALIGN],
            orientation=call.data[ATTR_ORIENTATION],
            line_spacing=call.data[ATTR_LINE_SPACING],
            switch_to_image=call.data[ATTR_SWITCH_PAGE],
        )
        # Returned to the caller when `return_response: true` is used, so the
        # "did it use my font / how many lines" question is answerable.
        report = runtime.state.last_upload_report
        return {
            "font": layout.font or "built-in",
            "font_size": layout.font_size,
            "line_count": layout.line_count,
            "lines": list(layout.lines),
            "upload_sequence": report.sequence_text if report else None,
            "seconds": round(report.total_seconds, 1) if report else None,
        }

    async def _async_list_fonts(call: ServiceCall) -> dict[str, object]:
        text = call.data.get(ATTR_TEXT) or None
        return await hass.async_add_executor_job(describe_fonts, text)

    async def _async_upload_firmware(call: ServiceCall) -> dict[str, object]:
        runtime = _async_get_runtime(hass, call.data[ATTR_DEVICE_ID])
        path = call.data[ATTR_PATH]
        try:
            image = await hass.async_add_executor_job(Path(path).read_bytes)
        except OSError as err:
            raise ServiceValidationError(f"cannot read firmware image: {err}") from err
        try:
            report = await runtime.async_ota(image)
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        return {
            "image_bytes": report.image_bytes,
            "chunks": report.chunks,
            "seconds": round(report.seconds, 1),
            "sha256": report.sha256,
        }

    async def _async_set_page(call: ServiceCall) -> None:
        runtime = _async_get_runtime(hass, call.data[ATTR_DEVICE_ID])
        await runtime.async_set_page(call.data[ATTR_PAGE])

    async def _async_sync_time(call: ServiceCall) -> None:
        runtime = _async_get_runtime(hass, call.data[ATTR_DEVICE_ID])
        await runtime.async_sync_time(call.data.get(ATTR_DATETIME))

    async def _async_activate_led(call: ServiceCall) -> None:
        runtime = _async_get_runtime(hass, call.data[ATTR_DEVICE_ID])
        mode = call.data[ATTR_MODE]
        if mode == "off":
            await runtime.async_led_off()
            return
        color = tuple(call.data[ATTR_COLOR])
        await runtime.async_set_led(
            color,
            call.data[ATTR_BRIGHTNESS],
            blink=mode == "blink",
            repeats=call.data[ATTR_REPEATS],
        )

    hass.services.async_register(
        DOMAIN, SERVICE_UPLOAD_IMAGE, _async_upload_image, schema=UPLOAD_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_UPLOAD_TEXT,
        _async_upload_text,
        schema=UPLOAD_TEXT_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_LIST_FONTS,
        _async_list_fonts,
        schema=LIST_FONTS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_PAGE, _async_set_page, schema=SET_PAGE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SYNC_TIME, _async_sync_time, schema=SYNC_TIME_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ACTIVATE_LED, _async_activate_led, schema=ACTIVATE_LED_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_UPLOAD_FIRMWARE,
        _async_upload_firmware,
        schema=vol.Schema(
            {
                vol.Required(ATTR_DEVICE_ID): cv.string,
                vol.Required(ATTR_PATH): cv.string,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )


def _async_get_runtime(hass: HomeAssistant, device_id: str) -> OpenDisplayRuntime:
    """Resolve a device id to the loaded config entry runtime."""
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="device_not_found",
            translation_placeholders={"device_id": device_id},
        )

    address: str | None = None
    for domain, identifier in device.identifiers:
        if domain == DOMAIN:
            address = identifier
            break
    if address is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="device_not_found",
            translation_placeholders={"device_id": device_id},
        )

    entry: ConfigEntry | None = hass.config_entries.async_entry_for_domain_unique_id(
        DOMAIN, address
    )
    if entry is None or entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_not_loaded",
            translation_placeholders={"address": address},
        )
    runtime: OpenDisplayRuntime = entry.runtime_data
    return runtime


# ---------------------------------------------------------------------------
# Media resolution
# ---------------------------------------------------------------------------
async def _async_fetch_image(hass: HomeAssistant, media: dict | str) -> bytes:
    """Return the raw bytes of the media selector / URL input."""
    if isinstance(media, str):
        return await _async_download(hass, media)

    media_content_id = media.get("media_content_id") or ""
    if not media_content_id:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="invalid_media"
        )

    domain, _, entity_id = media_content_id.removeprefix("media-source://").partition(
        "/"
    )
    if domain in _SNAPSHOT_DOMAINS:
        # media_source resolves camera/image entities to an endless MJPEG
        # stream; a panel needs the single frame that is current now.
        integration = await hass.async_add_import_executor_job(
            importlib.import_module, f"homeassistant.components.{domain}"
        )
        try:
            snapshot = await integration.async_get_image(hass, entity_id)
        except HomeAssistantError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="media_snapshot_error",
                translation_placeholders={"error": str(err)},
            ) from err
        return snapshot.content

    try:
        resolved = await async_resolve_media(hass, media_content_id, None)
    except HomeAssistantError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="media_resolve_error",
            translation_placeholders={"error": str(err)},
        ) from err

    if resolved.path is not None:
        return await hass.async_add_executor_job(
            _read_file, str(resolved.path)
        )
    if resolved.url is None:  # pragma: no cover - defensive
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="invalid_media"
        )
    return await _async_download(hass, resolved.url)


def _read_file(path: str) -> bytes:
    """Executor helper: read a local media file."""
    with open(path, "rb") as handle:  # noqa: PTH123 - explicit local media path
        return handle.read()


async def _async_download(hass: HomeAssistant, url: str) -> bytes:
    """Download an absolute image URL."""
    if not url.startswith(("http://", "https://")):
        # media_source always resolves to an absolute URL; a bare path here can
        # only come from a malformed call.
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="invalid_media"
        )
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            resp.raise_for_status()
            return await resp.read()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise OpenDisplayError("media_download_error", {"error": str(err)}) from err


__all__ = [
    "async_setup_services",
    "SERVICE_LIST_FONTS",
    "SERVICE_ACTIVATE_LED",
    "SERVICE_SET_PAGE",
    "SERVICE_SYNC_TIME",
    "SERVICE_UPLOAD_IMAGE",
    "SERVICE_UPLOAD_TEXT",
]
