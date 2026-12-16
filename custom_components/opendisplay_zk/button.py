"""Buttons: clock calibration, boot page, stored-image erase."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OpenDisplayConfigEntry
from .entity import OpenDisplayEntity
from .runtime import OpenDisplayRuntime

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenDisplayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the action buttons for one tag."""
    runtime = entry.runtime_data
    entities: list[ButtonEntity] = [
        OpenDisplaySyncTimeButton(runtime),
        OpenDisplayHomeButton(runtime),
    ]
    if runtime.model.has_image_store:
        # The 4.2" build has no image store, so the command would always NACK.
        entities.append(OpenDisplayClearImageButton(runtime))
    async_add_entities(entities)


class OpenDisplaySyncTimeButton(OpenDisplayEntity, ButtonEntity):
    """Write the Home Assistant clock to the tag (CTS, vendor command 0x00A0)."""

    _attr_translation_key = "sync_time"
    _attr_icon = "mdi:clock-check-outline"

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "sync_time")

    async def async_press(self) -> None:
        """Calibrate the tag clock now."""
        await self.runtime.async_sync_time()


class OpenDisplayHomeButton(OpenDisplayEntity, ButtonEntity):
    """Show the boot page (device name and QR code) on the panel."""

    _attr_translation_key = "home_page"
    _attr_icon = "mdi:home-outline"

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "home_page")

    async def async_press(self) -> None:
        """Switch the panel to the boot page (vendor page mode 3)."""
        await self.runtime.async_set_page("home")


class OpenDisplayClearImageButton(OpenDisplayEntity, ButtonEntity):
    """Erase the image stored in the tag's flash (0x00A5)."""

    _attr_translation_key = "clear_image"
    _attr_icon = "mdi:image-off-outline"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "clear_image")

    async def async_press(self) -> None:
        """Erase the persisted frame; the tag falls back to the boot page."""
        await self.runtime.async_clear_image()
