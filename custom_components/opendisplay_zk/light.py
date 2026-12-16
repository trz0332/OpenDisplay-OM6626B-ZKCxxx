"""Light entity: the tag's RGB status LED (firmware LED flash program)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ATTR_RGB_COLOR, ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import OpenDisplayConfigEntry
from .const import LED_BRIGHTNESS_MAX
from .entity import OpenDisplayEntity
from .runtime import OpenDisplayRuntime

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenDisplayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the LED light."""
    async_add_entities([OpenDisplayLedLight(entry.runtime_data)])


class OpenDisplayLedLight(OpenDisplayEntity, LightEntity, RestoreEntity):
    """The single on-board RGB LED.

    The firmware only plays flash programs, so "on" is a program of 10 ms
    flashes with a 1 ms gap repeated forever, which reads as a steady colour.
    Brightness is 1..16 on the wire and is scaled to Home Assistant's 1..255.
    """

    _attr_translation_key = "led"
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "led")
        self._attr_is_on = False
        self._attr_rgb_color = runtime.led_color
        self._attr_brightness = self._to_brightness_255(runtime.led_brightness)

    @staticmethod
    def _to_brightness_255(level: int) -> int:
        """Scale firmware brightness 1..16 to Home Assistant 1..255."""
        level = max(1, min(LED_BRIGHTNESS_MAX, level))
        return max(1, round((level - 1) * 255 / (LED_BRIGHTNESS_MAX - 1)))

    @staticmethod
    def _to_firmware_brightness(value: int) -> int:
        """Scale Home Assistant brightness 1..255 to firmware 1..16."""
        return max(1, min(LED_BRIGHTNESS_MAX, round(value * (LED_BRIGHTNESS_MAX - 1) / 255) + 1))

    async def async_added_to_hass(self) -> None:
        """Restore the last colour/brightness choice."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is None:
            return
        if last.attributes.get("rgb_color") is not None:
            self._attr_rgb_color = tuple(last.attributes["rgb_color"])
        if last.attributes.get("brightness") is not None:
            self._attr_brightness = int(last.attributes["brightness"])

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Light the LED with the requested colour and brightness."""
        color = kwargs.get(ATTR_RGB_COLOR) or self._attr_rgb_color or self.runtime.led_color
        brightness = int(kwargs.get(ATTR_BRIGHTNESS) or self._attr_brightness or 255)
        await self.runtime.async_set_led(
            tuple(color), self._to_firmware_brightness(brightness)
        )
        self._attr_is_on = True
        self._attr_rgb_color = tuple(color)
        self._attr_brightness = brightness
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the LED program (LED off)."""
        await self.runtime.async_led_off()
        self._attr_is_on = False
        self.async_write_ha_state()

    def _handle_update(self) -> None:
        """Mirror LED changes made by the service."""
        state = self.runtime.state
        self._attr_is_on = state.led_on
        if state.led_color is not None:
            self._attr_rgb_color = state.led_color
        if state.led_brightness is not None:
            self._attr_brightness = self._to_brightness_255(state.led_brightness)
        super()._handle_update()
