"""Select entity: which page the tag shows."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import OpenDisplayConfigEntry
from .entity import OpenDisplayEntity
from .runtime import OpenDisplayRuntime

PARALLEL_UPDATES = 1

# Order shown in the UI.  "ruler" is the firmware's calibration pattern.
PAGE_OPTIONS: list[str] = ["image", "calendar", "home", "ruler"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenDisplayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the page select."""
    async_add_entities([OpenDisplayPageSelect(entry.runtime_data)])


class OpenDisplayPageSelect(OpenDisplayEntity, SelectEntity, RestoreEntity):
    """Switch between the uploaded picture, the calendar and the boot page."""

    _attr_translation_key = "page"
    _attr_options = PAGE_OPTIONS
    _attr_current_option = "image"

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "page")

    async def async_added_to_hass(self) -> None:
        """Restore the last selected page (the tag forgets it on power loss)."""
        await super().async_added_to_hass()
        if self.runtime.state.page is not None:
            self._attr_current_option = self.runtime.state.page
            return
        last = await self.async_get_last_state()
        if last is not None and last.state in self.options:
            self._attr_current_option = last.state

    @callback
    def _handle_update(self) -> None:
        """Mirror page changes made by buttons or services."""
        if self.runtime.state.page is not None:
            self._attr_current_option = self.runtime.state.page
        super()._handle_update()

    async def async_select_option(self, option: str) -> None:
        """Show ``option`` on the panel."""
        await self.runtime.async_set_page(option)
        self._attr_current_option = option
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, str | bool | None]:
        """Expose what the firmware currently does for this page."""
        return {
            "page": self._attr_current_option,
            "clock_calibrated": self.runtime.state.last_time_sync is not None,
            "has_frame": self.runtime.has_frame,
        }
