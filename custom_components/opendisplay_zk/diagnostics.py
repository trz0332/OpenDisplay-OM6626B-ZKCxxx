"""Diagnostics support for the OpenDisplay integration."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import OpenDisplayConfigEntry
from .text_render import describe_fonts


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: OpenDisplayConfigEntry
) -> dict[str, Any]:
    """Return the runtime state of one tag (no secrets are stored)."""
    runtime = entry.runtime_data
    return {
        "entry": {
            "title": entry.title,
            "unique_id": entry.unique_id,
            "version": entry.version,
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
        "state": runtime.as_diagnostics(),
        "text_fonts": describe_fonts(),
    }
