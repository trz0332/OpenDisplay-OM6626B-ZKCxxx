"""Diagnostic sensors: firmware, battery voltage, RSSI and timestamps."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfElectricPotential,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OpenDisplayConfigEntry
from .entity import OpenDisplayEntity
from .runtime import OpenDisplayRuntime

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenDisplayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the diagnostic sensors for one tag."""
    runtime = entry.runtime_data
    async_add_entities(
        [
            OpenDisplayFirmwareSensor(runtime),
            OpenDisplayBatteryVoltageSensor(runtime),
            OpenDisplayRssiSensor(runtime),
            OpenDisplayLastSyncSensor(runtime),
            OpenDisplayLastUploadSensor(runtime),
        ]
    )


class OpenDisplayFirmwareSensor(OpenDisplayEntity, SensorEntity):
    """Firmware version reported by CMD_FIRMWARE_VERSION (0x0043)."""

    _attr_translation_key = "firmware_version"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:chip"

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "firmware_version")

    @property
    def native_value(self) -> str | None:
        """Return ``major.minor.patch``."""
        firmware = self.runtime.state.firmware
        return str(firmware) if firmware is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Expose the build fingerprint."""
        firmware = self.runtime.state.firmware
        return {
            "build_sha": firmware.sha if firmware else None,
            "board": self.runtime.model.board,
        }


class OpenDisplayRssiSensor(OpenDisplayEntity, SensorEntity):
    """Signal strength of the tag's advertisements."""

    _attr_translation_key = "rssi"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_entity_registry_enabled_default = False

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "rssi")

    @property
    def native_value(self) -> int | None:
        """Return the most recent RSSI in dBm."""
        return self.runtime.state.rssi


class OpenDisplayBatteryVoltageSensor(OpenDisplayEntity, SensorEntity):
    """Battery voltage reported in the tag's manufacturer data."""

    _attr_translation_key = "battery_voltage"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_suggested_display_precision = 2

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "battery_voltage")

    @property
    def native_value(self) -> float | None:
        """Return the last valid VBAT sample in volts."""
        mv = self.runtime.state.battery_voltage_mv
        return None if mv is None else mv / 1000


class _TimestampSensor(OpenDisplayEntity, SensorEntity):
    """Base class for a diagnostic timestamp."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def _timestamp(self) -> datetime | None:
        raise NotImplementedError

    @property
    def native_value(self) -> datetime | None:
        """Return the timestamp, or None when it never happened."""
        return self._timestamp()


class OpenDisplayLastSyncSensor(_TimestampSensor):
    """When the clock was last written to the tag."""

    _attr_translation_key = "last_time_sync"
    _attr_icon = "mdi:clock-check-outline"

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "last_time_sync")

    def _timestamp(self) -> datetime | None:
        return self.runtime.state.last_time_sync


class OpenDisplayLastUploadSensor(_TimestampSensor):
    """When a frame was last transmitted."""

    _attr_translation_key = "last_upload"
    _attr_icon = "mdi:image-check-outline"

    def __init__(self, runtime: OpenDisplayRuntime) -> None:
        super().__init__(runtime, "last_upload")

    def _timestamp(self) -> datetime | None:
        return self.runtime.state.last_upload
