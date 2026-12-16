"""Constants for the OpenDisplay (OM6626B / ZKONG ESL) integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "opendisplay_zk"
MANUFACTURER: Final = "ZKONG"

# Config entry data / options.
CONF_MODEL: Final = "model"
CONF_TIME_SYNC_HOURS: Final = "time_sync_hours"
CONF_LED_COLOR: Final = "led_color"
CONF_LED_BRIGHTNESS: Final = "led_brightness"
CONF_FONT_PATH: Final = "font_path"

MODEL_AUTO: Final = "auto"

DEFAULT_TIME_SYNC_HOURS: Final = 6
TIME_SYNC_OPTIONS: Final = (0, 1, 3, 6, 12, 24)
DEFAULT_LED_COLOR: Final = (255, 0, 0)
DEFAULT_LED_BRIGHTNESS: Final = 8
LED_BRIGHTNESS_MAX: Final = 16

# Text rendering defaults (mirrors the toolbox text card).
DEFAULT_FONT_SIZE: Final = 28
DEFAULT_LINE_SPACING: Final = 1.25
TEXT_FONT_SIZES: Final = (10, 12, 16, 20, 24, 28, 32, 40, 48, 56, 64, 80)

# Connection / command budgets (seconds).
CONNECT_TIMEOUT: Final = 20.0
COMMAND_TIMEOUT: Final = 10.0
SETUP_TIMEOUT: Final = 45.0

# Marker for the upload implementation: data first, page mode afterwards.
# Surfaced in diagnostics and the startup log so a stale copy is obvious.
UPLOAD_ORDER: Final = "stream-then-page-mode"
