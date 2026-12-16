"""Image entity: the last frame transmitted to the tag."""

from __future__ import annotations

from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
import homeassistant.util.dt as dt_util

from . import OpenDisplayConfigEntry
from .entity import OpenDisplayEntity
from .runtime import OpenDisplayRuntime

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenDisplayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the preview image entity."""
    async_add_entities([OpenDisplayImageEntity(hass, entry.runtime_data)])


class OpenDisplayImageEntity(OpenDisplayEntity, ImageEntity):
    """Preview of the frame currently on the panel, as the panel shows it."""

    _attr_translation_key = "content"
    _attr_content_type = "image/jpeg"

    def __init__(self, hass: HomeAssistant, runtime: OpenDisplayRuntime) -> None:
        ImageEntity.__init__(self, hass)
        OpenDisplayEntity.__init__(self, runtime, "content")
        self._seen_upload = runtime.state.last_upload

    async def async_image(self) -> bytes | None:
        """Return the JPEG preview of the last transmitted frame."""
        return await self.hass.async_add_executor_job(self.runtime.preview_jpeg)

    @callback
    def _handle_update(self) -> None:
        """Refresh the preview cache stamp when a new frame was transmitted."""
        if self.runtime.state.last_upload != self._seen_upload:
            self._seen_upload = self.runtime.state.last_upload
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_update()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the upload progress and the last error, if any."""
        state = self.runtime.state
        return {
            "page": state.page,
            "upload_progress": state.upload_progress,
            "last_upload": state.last_upload.isoformat() if state.last_upload else None,
            "last_error": state.last_error,
            "frame_bytes": len(self.runtime.frame) if self.runtime.frame else 0,
            "last_upload_sequence": (
                state.last_upload_report.sequence_text
                if state.last_upload_report
                else None
            ),
            "last_upload_seconds": (
                round(state.last_upload_report.total_seconds, 1)
                if state.last_upload_report
                else None
            ),
            "text_font": state.last_text.font if state.last_text else None,
            "text_size": state.last_text.font_size if state.last_text else None,
        }
