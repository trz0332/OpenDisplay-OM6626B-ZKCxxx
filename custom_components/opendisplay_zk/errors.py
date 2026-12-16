"""Exceptions raised by the OpenDisplay integration."""

from __future__ import annotations

from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN


class OpenDisplayError(HomeAssistantError):
    """Base class for every error surfaced to Home Assistant."""

    def __init__(
        self,
        translation_key: str,
        placeholders: dict[str, str | int | float | None] | None = None,
    ) -> None:
        super().__init__(
            translation_domain=DOMAIN,
            translation_key=translation_key,
            translation_placeholders=placeholders,
        )
        self.translation_key = translation_key


class DeviceUnavailableError(OpenDisplayError):
    """The tag is not advertising or the link could not be opened."""


class DeviceBusyError(OpenDisplayError):
    """The panel is refreshing (or a transfer is running) and refused the command."""


class ProtocolError(OpenDisplayError):
    """The firmware answered with a NACK or an unexpected frame."""


class InvalidImageError(OpenDisplayError):
    """The supplied data is not a usable image."""


class TextRenderError(OpenDisplayError):
    """The text could not be rendered (empty text, bad option, missing font)."""
