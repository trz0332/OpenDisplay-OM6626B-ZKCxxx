"""Config and options flow for OpenDisplay ZK (OM6626B) tags."""

from __future__ import annotations

from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    ColorRGBSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from . import protocol as od
from .const import (
    CONF_FONT_PATH,
    CONF_LED_BRIGHTNESS,
    CONF_LED_COLOR,
    CONF_MODEL,
    CONF_TIME_SYNC_HOURS,
    DEFAULT_LED_BRIGHTNESS,
    DEFAULT_LED_COLOR,
    DEFAULT_TIME_SYNC_HOURS,
    DOMAIN,
    MODEL_AUTO,
    TIME_SYNC_OPTIONS,
)

MODEL_LABELS: tuple[SelectOptionDict, ...] = (
    SelectOptionDict(value=od.MODEL_21.key, label='2.13" 122x250 (ZKC21B-NAE4)'),
    SelectOptionDict(value=od.MODEL_42.key, label='4.2" 400x300 (ZKC42B-NE4)'),
)

ADDRESS_LABELS: tuple[SelectOptionDict, ...] = (
    *MODEL_LABELS,
    SelectOptionDict(value=MODEL_AUTO, label="Auto-detect from the device name"),
)


def _model_selector() -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=list(MODEL_LABELS), mode=SelectSelectorMode.DROPDOWN
        )
    )


def _option_selector() -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=list(ADDRESS_LABELS), mode=SelectSelectorMode.DROPDOWN
        )
    )


def _title(address: str, name: str | None) -> str:
    """Build the config entry title from the advertised name."""
    if name:
        return name
    return f"OpenDisplay ZK {address.replace(':', '')[-6:]}"


def _model_label(key: str) -> str:
    """Human label for a model key, for the confirmation dialog."""
    for option in MODEL_LABELS:
        if option["value"] == key:
            return str(option["label"])
    return key


def _visible_tags(hass) -> str:
    """List the OpenDisplay tags Home Assistant is currently seeing.

    Shown in the manual-add form so the address can be copied instead of typed
    from memory.  Returns a placeholder when nothing is in range.
    """
    try:
        infos = bluetooth.async_discovered_service_info(hass)
    except Exception:  # noqa: BLE001 - never break the form over a scan
        return "-"
    tags = [
        f"{info.name} ({info.address})"
        for info in infos
        if (info.name or "").upper().startswith("OD-")
    ]
    return ", ".join(sorted(tags)) if tags else "-"


class OpenDisplayConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle discovery and manual setup."""

    VERSION = 1

    def __init__(self) -> None:
        self._address: str | None = None
        self._name: str | None = None
        self._model: str | None = None

    # -- Bluetooth discovery ---------------------------------------------
    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a tag found by the Bluetooth integration."""
        address = discovery_info.address.upper()
        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()
        self._address = address
        self._name = discovery_info.name
        # Home Assistant does not fill in title placeholders for Bluetooth
        # discoveries; the flow has to do it, otherwise the discovery card shows
        # "opendisplay_zk / OpenDisplay ZK" instead of the device name.
        self.context["title_placeholders"] = {"name": self._name or address}

        model = od.model_from_name(discovery_info.name)
        if model is None:
            # Cannot tell a 2.13" from a 4.2" without the name; ask.
            return await self.async_step_model()
        self._model = model.key
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the discovered device."""
        assert self._address is not None
        assert self._model is not None
        if user_input is not None:
            return self.async_create_entry(
                title=_title(self._address, self._name),
                data={CONF_MODEL: self._model, "name": self._name},
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={
                "name": self._name or self._address,
                "address": self._address,
                "model": _model_label(self._model),
            },
        )

    async def async_step_model(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the panel size when the advertised name is inconclusive."""
        if user_input is not None:
            self._model = user_input[CONF_MODEL]
            if self._address is None:
                return await self.async_step_user()
            return await self.async_step_bluetooth_confirm()
        return self.async_show_form(
            step_id="model",
            data_schema=vol.Schema({vol.Required(CONF_MODEL): _model_selector()}),
            description_placeholders={"name": self._name or "OpenDisplay ZK"},
        )

    # -- Manual setup ----------------------------------------------------
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a tag by Bluetooth address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            address = str(user_input["address"]).strip().upper().replace("-", ":")
            if len(address.split(":")) != 6:
                errors["address"] = "invalid_address"
            else:
                await self.async_set_unique_id(address, raise_on_progress=False)
                self._abort_if_unique_id_configured()
                if (
                    bluetooth.async_ble_device_from_address(
                        self.hass, address, connectable=True
                    )
                    is None
                ):
                    errors["address"] = "not_found"
                else:
                    self._address = address
                    self._name = user_input.get("name") or None
                    self._model = user_input.get(CONF_MODEL) or MODEL_AUTO
                    self.context["title_placeholders"] = {
                        "name": self._name or address
                    }
                    if self._model != MODEL_AUTO:
                        return self.async_create_entry(
                            title=_title(address, self._name),
                            data={CONF_MODEL: self._model, "name": self._name},
                        )
                    return await self.async_step_model()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("address"): cv.string,
                    vol.Optional("name"): cv.string,
                    vol.Optional(CONF_MODEL, default=MODEL_AUTO): _option_selector(),
                }
            ),
            errors=errors,
            description_placeholders={"visible": _visible_tags(self.hass)},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return OpenDisplayOptionsFlow()


class OpenDisplayOptionsFlow(OptionsFlow):
    """Panel size, clock calibration cadence and LED defaults."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the integration options."""
        entry = self.config_entry
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        options = entry.options
        model = options.get(CONF_MODEL) or entry.data.get(CONF_MODEL) or MODEL_AUTO
        hours = options.get(CONF_TIME_SYNC_HOURS, DEFAULT_TIME_SYNC_HOURS)
        runtime = getattr(entry, "runtime_data", None)
        color = list(options.get(CONF_LED_COLOR) or DEFAULT_LED_COLOR)
        brightness = options.get(CONF_LED_BRIGHTNESS, DEFAULT_LED_BRIGHTNESS)
        if runtime is not None:
            color = list(runtime.led_color)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_MODEL, default=model): _option_selector(),
                    vol.Optional(CONF_TIME_SYNC_HOURS, default=hours): vol.In(
                        TIME_SYNC_OPTIONS
                    ),
                    vol.Optional(CONF_LED_COLOR, default=color): ColorRGBSelector(),
                    vol.Optional(
                        CONF_LED_BRIGHTNESS, default=brightness
                    ): vol.All(vol.Coerce(int), vol.Range(min=1, max=16)),
                    vol.Optional(
                        CONF_FONT_PATH, default=options.get(CONF_FONT_PATH, "")
                    ): cv.string,
                }
            ),
            description_placeholders={"font_dir": "/config/fonts"},
        )
