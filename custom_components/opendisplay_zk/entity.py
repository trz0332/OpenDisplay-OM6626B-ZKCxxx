"""Shared entity plumbing for the OpenDisplay integration."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, MANUFACTURER
from .runtime import OpenDisplayRuntime


class OpenDisplayEntity(Entity):
    """Base entity bound to one tag and its runtime state."""

    _attr_has_entity_name = True

    def __init__(self, runtime: OpenDisplayRuntime, key: str) -> None:
        self.runtime = runtime
        self._attr_unique_id = f"{runtime.address}-{key}"
        device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, runtime.address)},
            identifiers={(DOMAIN, runtime.address)},
            manufacturer=MANUFACTURER,
            model=f"{runtime.model.board} ({runtime.model.panel_name})",
            serial_number=runtime.address,
        )
        if runtime.state.firmware is not None:
            device_info["sw_version"] = str(runtime.state.firmware)
        self._attr_device_info = device_info

    @property
    def available(self) -> bool:
        """Availability follows the BLE advertisement stream."""
        return self.runtime.state.available

    async def async_added_to_hass(self) -> None:
        """Subscribe to runtime state updates."""
        await super().async_added_to_hass()
        self.async_on_remove(self.runtime.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        """Write the new runtime state to Home Assistant."""
        self.async_write_ha_state()
