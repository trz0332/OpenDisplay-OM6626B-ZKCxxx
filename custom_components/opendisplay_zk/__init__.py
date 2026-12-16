"""Integration for OpenDisplay e-paper tags running the OM6626B firmware.

This is a port of the official OpenDisplay Home Assistant integration to the
ZKONG ESL port (``OpenDisplay-OM6626B``).  It speaks that firmware's protocol
directly over Bluetooth, without the ``py-opendisplay`` client library:

* clock calibration (vendor command ``0x00A0``, 10-byte CTS payload),
* picture upload (``0x0070/0x0071/0x0072``, 4-colour 2 bpp frames),
* page switching: picture ``0``, calendar ``1``, ruler ``2``, boot page ``3``
  (vendor command ``0x00A2``),
* status LED (``0x0073`` flash program / ``0x0075`` stop),
* stored-image erase (``0x00A5``, 2.13" boards only).

See ``README.md`` in this directory for the wire details and the entity list.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .runtime import OpenDisplayRuntime
from .services import async_setup_services

type OpenDisplayConfigEntry = ConfigEntry[OpenDisplayRuntime]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.BUTTON,
    Platform.IMAGE,
    Platform.LIGHT,
    Platform.SELECT,
    Platform.SENSOR,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the integration (registers the services)."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: OpenDisplayConfigEntry) -> bool:
    """Set up one tag from a config entry."""
    runtime = OpenDisplayRuntime(hass, entry)
    await runtime.async_setup()
    entry.runtime_data = runtime

    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(runtime.async_stop)
    await runtime.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OpenDisplayConfigEntry) -> bool:
    """Unload one tag."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_options_updated(
    hass: HomeAssistant, entry: OpenDisplayConfigEntry
) -> None:
    """Reload the entry when the panel model or defaults change."""
    await hass.config_entries.async_reload(entry.entry_id)
