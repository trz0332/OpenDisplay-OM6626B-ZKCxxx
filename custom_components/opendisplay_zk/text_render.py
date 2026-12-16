"""Render text into a panel frame (port of ``toolbox/tag.html`` 文字 feature).

The web toolbox laid text out on a canvas with a system font, auto-wrapped and
auto-shrunk it, then transposed the landscape canvas into the panel's portrait
frame.  This module does the same with Pillow so Home Assistant can show text
without a browser.

Orientation
-----------
* ``landscape`` (default): lay the text out on the panel as seen upright
  (250x122 on the 2.13", 400x300 on the 4.2") and map it into the panel frame.
  The 2.13" glass is mounted sideways and its row axis is reversed, so the
  mapping is ``frame[row, col] = visual[height - 1 - row, col]``.
* ``portrait``: draw straight into the panel frame, which is what the toolbox
  called 竖排 (the text appears rotated by 90 degrees on the 2.13").
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import logging
from pathlib import Path
import re
import time

from PIL import Image, ImageChops, ImageDraw, ImageFont

from .errors import TextRenderError
from .imaging import PALETTE, quantize
from .protocol import Model

_LOGGER = logging.getLogger(__name__)

INKS: dict[str, int] = {"black": 0, "white": 1, "yellow": 2, "red": 3}
BACKGROUNDS: tuple[str, ...] = ("auto", "white", "black")
ALIGNS: tuple[str, ...] = ("left", "center", "right")
VALIGNS: tuple[str, ...] = ("top", "middle", "bottom")
ORIENTATIONS: tuple[str, ...] = ("landscape", "portrait")

MIN_FONT_SIZE = 8
MAX_FONT_SIZE = 160
DEFAULT_FONT_SIZE = 28
DEFAULT_LINE_SPACING = 1.25

# Where a font may live.  ``/config/fonts`` is the documented place, and the
# component's own ``fonts/`` directory is scanned as well so a font can simply be
# dropped next to the integration (handy for Docker, no extra volume needed).
_COMPONENT_DIR = Path(__file__).resolve().parent
FONT_DIRS: tuple[str, ...] = (
    str(_COMPONENT_DIR / "fonts"),
    "/config/fonts",
    "/config/custom_components/opendisplay_zk/fonts",
    "/config/www",
    "/usr/local/share/fonts",
    "/usr/share/fonts",
    "/system/fonts",
    "/Library/Fonts",
)
# How long a directory scan is reused.  Copying a font into /config/fonts then
# retrying works without restarting Home Assistant.  The cache is keyed by the
# directory tuple so tests (and code) that change FONT_DIRS rescans immediately.
FONT_SCAN_TTL_S = 10.0
_FONT_CACHE: tuple[tuple[str, ...], float, tuple[Path, ...]] | None = None
FONT_SUFFIXES = {".ttf", ".otf", ".ttc"}

# Preferred file-name fragments; CJK-ready fonts first.
_PREFERRED = (
    "notosanscjk",
    "notosanssc",
    "notosanstc",
    "sourcehans",
    "sourcehan",
    "source",
    "cjk",
    "wqy",
    "msyh",
    "simhei",
    "simsun",
    "pingfang",
    "droid",
    "dejavu",
    "liberation",
    "arial",
    "roboto",
)

# Fonts that contain symbols instead of letters: a Home Assistant `/config/www`
# often holds a Material Design Icons or Font Awesome webfont, and picking one of
# those renders an empty (white) frame.  They are never auto-selected.
_SKIP_FONTS = (
    "materialdesign",
    "materialicons",
    "material-icons",
    "mdi",
    "fontawesome",
    "font-awesome",
    "fa-solid",
    "fa-regular",
    "fa-brands",
    "glyphicon",
    "icon",
    "emoji",
    "symbol",
    "webdings",
    "wingding",
    "marlett",
)

_TOKEN = re.compile(r"[A-Za-z0-9]+|.", re.S)
_CJK_THRESHOLD = 0x2E7F  # CJK radicals start at U+2E80


@dataclass(frozen=True)
class TextLayout:
    """What the renderer decided, for logging and diagnostics."""

    lines: tuple[str, ...]
    font_size: int
    line_height: int
    widest: int
    total_height: int
    font: str | None

    @property
    def line_count(self) -> int:
        """Number of rendered lines."""
        return len(self.lines)


def needs_cjk(text: str) -> bool:
    """Whether the text contains characters outside the Latin default font."""
    return any(ord(char) > _CJK_THRESHOLD for char in text)


def _score(path: Path) -> int:
    name = path.name.lower()
    for index, fragment in enumerate(_PREFERRED):
        if fragment in name:
            return index
    return len(_PREFERRED)


def _is_icon_font(path: Path) -> bool:
    name = path.name.lower()
    return any(bad in name for bad in _SKIP_FONTS)


def _scan_fonts() -> tuple[Path, ...]:
    found: list[Path] = []
    for directory in FONT_DIRS:
        root = Path(directory)
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if (
                path.suffix.lower() in FONT_SUFFIXES
                and path.is_file()
                and not _is_icon_font(path)
            ):
                found.append(path)
    found.sort(key=lambda path: (_score(path), str(path)))
    return tuple(found)


def _system_fonts(*, refresh: bool = False) -> tuple[Path, ...]:
    """Discover usable text font files, rescanning at most every few seconds."""
    global _FONT_CACHE
    now = time.monotonic()
    dirs = tuple(FONT_DIRS)
    if (
        refresh
        or _FONT_CACHE is None
        or _FONT_CACHE[0] != dirs
        or now - _FONT_CACHE[1] >= FONT_SCAN_TTL_S
    ):
        _FONT_CACHE = (dirs, now, _scan_fonts())
    return _FONT_CACHE[2]


def _looks_cjk(path: Path) -> bool:
    name = path.name.lower()
    return any(
        fragment in name
        for fragment in ("cjk", "sc", "tc", "wqy", "msyh", "simhei", "simsun", "pingfang", "sourcehan")
    )


# A private-use codepoint: reliably unmapped, so its bitmap is a font's .notdef.
_NOTDEF_PROBE = "\ue000"
_PROBE_SIZE = 32


@lru_cache(maxsize=512)
def _glyph_mask(path: str | None, char: str) -> bytes:
    """Bitmap of one glyph at a probe size, used for coverage checks."""
    return bytes(_load_font(path, _PROBE_SIZE).getmask(char))


def _covers_cjk(path: Path | None, text: str) -> bool:
    """Whether the font actually maps the CJK characters of ``text``."""
    chars = {char for char in text if ord(char) > _CJK_THRESHOLD and not char.isspace()}
    if not chars:
        return True
    key = str(path) if path else None
    notdef = _glyph_mask(key, _NOTDEF_PROBE)
    return all(_glyph_mask(key, char) != notdef for char in chars)


def _resolve_font_argument(value: str) -> Path:
    """Accept absolute paths plus ``fonts/x.ttf`` relative to /config or the component."""
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    for base in (Path("/config"), _COMPONENT_DIR, Path.cwd()):
        candidate = base / path
        if candidate.is_file():
            return candidate
    return path


def candidate_fonts(explicit: str | None, text: str) -> list[Path | None]:
    """Return the font files to try, in order (``None`` = Pillow's built-in).

    The caller tries each one until the text actually produces ink, so a font
    that exists but cannot render the characters (an icon font, a CJK font
    without Latin glyphs, ...) is skipped instead of producing a blank frame.
    For CJK text, fonts that map the characters to .notdef are filtered out so
    the caller reports "font required" instead of drawing tofu boxes.
    """
    if explicit:
        path = _resolve_font_argument(explicit)
        if not path.is_file():
            raise TextRenderError("font_not_found", {"path": str(path)})
        if not _covers_cjk(path, text):
            raise TextRenderError("font_required")
        return [path]

    fonts = list(_system_fonts())
    if needs_cjk(text):
        usable = [path for path in fonts if _covers_cjk(path, text)]
        if not usable:
            raise TextRenderError(
                "font_required", {"dirs": ", ".join(str(d) for d in FONT_DIRS)}
            )
        usable.sort(key=lambda path: (0 if _looks_cjk(path) else 1, _score(path), str(path)))
        return usable  # type: ignore[return-value]
    # Latin text: try discovered fonts, then Pillow's built-in scalable font.
    return [*fonts, None]


@lru_cache(maxsize=64)
def _load_font(path: str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if path is None:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:  # pragma: no cover - Pillow < 10.1 has no scalable default
            return ImageFont.load_default()
    try:
        return ImageFont.truetype(str(path), size)
    except OSError as err:  # pragma: no cover - corrupt font files only
        raise TextRenderError("font_not_found", {"path": str(path)}) from err


def _wrap(
    text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, max_width: int
) -> list[str]:
    """Wrap each paragraph, preferring CJK per-character and Latin per-word breaks."""
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for token in _TOKEN.findall(paragraph):
            candidate = line + token
            if line and measure.textlength(candidate, font=font) > max_width:
                lines.append(line.rstrip())
                line = token
            else:
                line = candidate
        lines.append(line.rstrip())
    return lines or [""]


def _layout(
    text: str,
    font_path: str | None,
    font_size: int,
    max_width: int,
    max_height: int,
    line_spacing: float,
) -> tuple[list[str], int, int, int]:
    """Shrink the font until the wrapped text fits, toolbox style."""
    size = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(font_size)))
    while True:
        font = _load_font(str(font_path) if font_path else None, size)
        lines = _wrap(text, font, max_width)
        measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        widest = int(max((measure.textlength(line, font=font) for line in lines), default=0))
        line_height = max(1, round(size * line_spacing))
        if (widest <= max_width and len(lines) * line_height <= max_height) or size <= MIN_FONT_SIZE:
            return lines, size, line_height, widest
        size -= 1


def _visual_to_frame(image: Image.Image, model: Model) -> Image.Image:
    """Map the upright view onto the panel frame (the 2.13" is transposed+flipped)."""
    if model.key == "21":
        frame = Image.new("RGB", (model.width, model.height))
        source = image.load()
        target = frame.load()
        for row in range(model.height):
            visual_x = model.height - 1 - row
            for col in range(model.width):
                target[col, row] = source[visual_x, col]
        return frame
    # The 4.2" panel is drawn 1:1.
    return image


def _has_ink(image: Image.Image, background: tuple[int, int, int]) -> bool:
    """Whether anything was drawn on top of the page colour."""
    empty = Image.new("RGB", image.size, background)
    return ImageChops.difference(image, empty).getbbox() is not None


def _draws_text(path: Path | None, text: str) -> bool:
    """Whether this font actually puts pixels on the page for ``text``."""
    try:
        image, *_rest = _draw_text(
            text,
            (420, 220),
            path,
            32,
            False,
            PALETTE[0],
            PALETTE[1],
            "center",
            "middle",
            DEFAULT_LINE_SPACING,
            2,
        )
    except Exception:  # noqa: BLE001 - a broken font file is "no"
        return False
    return _has_ink(image, PALETTE[1])


def describe_fonts(text: str | None = None, *, refresh: bool = False) -> dict[str, object]:
    """Diagnostics: which directories were scanned and what each font can do."""
    fonts = _system_fonts(refresh=refresh)
    existing = [directory for directory in FONT_DIRS if Path(directory).is_dir()]
    entries: list[dict[str, object]] = []
    for path in fonts:
        entry: dict[str, object] = {"path": str(path), "name": path.name}
        if text:
            entry["covers_text"] = _covers_cjk(path, text)
            entry["draws_text"] = _draws_text(path, text)
        entries.append(entry)
    return {
        "dirs": list(FONT_DIRS),
        "existing_dirs": existing,
        "fonts": entries,
        "builtin_fallback": True,
        "text": text,
    }


def _draw_text(
    text: str,
    canvas_size: tuple[int, int],
    font_path: Path | None,
    font_size: int,
    bold: bool,
    ink_color: tuple[int, int, int],
    background_color: tuple[int, int, int],
    align: str,
    valign: str,
    line_spacing: float,
    margin: int,
) -> tuple[Image.Image, list[str], int, int, int]:
    """Lay the text out on ``canvas_size`` and draw it."""
    width, height = canvas_size
    margin = max(0, min(margin, min(width, height) // 4))
    lines, size, line_height, widest = _layout(
        text,
        font_path,
        font_size,
        width - 2 * margin,
        height - 2 * margin,
        line_spacing,
    )

    image = Image.new("RGB", canvas_size, background_color)
    draw = ImageDraw.Draw(image)
    loaded = _load_font(str(font_path) if font_path else None, size)
    stroke = max(1, round(size / 16)) if bold else 0

    total_height = len(lines) * line_height
    if valign == "top":
        top = margin
    elif valign == "bottom":
        top = height - margin - total_height
    else:
        top = (height - total_height) // 2

    if align == "left":
        x, anchor_h = margin, "l"
    elif align == "right":
        x, anchor_h = width - margin, "r"
    else:
        x, anchor_h = width // 2, "m"

    for index, line in enumerate(lines):
        y = top + index * line_height + line_height // 2
        draw.text(
            (x, y),
            line,
            font=loaded,
            fill=ink_color,
            anchor=f"{anchor_h}m",
            stroke_width=stroke,
            stroke_fill=ink_color,
        )
    return image, lines, size, line_height, widest


def render_text_frame(
    text: str,
    model: Model,
    *,
    font: str | None = None,
    font_size: int = DEFAULT_FONT_SIZE,
    bold: bool = False,
    ink: str = "black",
    background: str = "auto",
    align: str = "center",
    valign: str = "middle",
    orientation: str = "landscape",
    line_spacing: float = DEFAULT_LINE_SPACING,
    margin: int = 3,
) -> tuple[bytes, TextLayout]:
    """Render ``text`` into a transmission-ready 2 bpp frame."""
    if not text or not text.strip():
        raise TextRenderError("text_empty")
    if ink not in INKS:
        raise TextRenderError("invalid_text_option", {"option": "ink"})
    if background not in BACKGROUNDS:
        raise TextRenderError("invalid_text_option", {"option": "background"})
    if align not in ALIGNS:
        raise TextRenderError("invalid_text_option", {"option": "align"})
    if valign not in VALIGNS:
        raise TextRenderError("invalid_text_option", {"option": "valign"})
    if orientation not in ORIENTATIONS:
        raise TextRenderError("invalid_text_option", {"option": "orientation"})
    if not 0.8 <= line_spacing <= 3.0:
        raise TextRenderError("invalid_text_option", {"option": "line_spacing"})

    ink_index = INKS[ink]
    if background == "auto":
        # White ink needs a dark background to be readable.
        background_index = 0 if ink_index == 1 else 1
    else:
        background_index = INKS[background]
    if background_index == ink_index:
        raise TextRenderError("invalid_text_option", {"option": "background"})
    ink_color = PALETTE[ink_index]
    background_color = PALETTE[background_index]

    if orientation == "portrait":
        canvas_size = (model.width, model.height)
    else:
        canvas_size = model.preview_size

    chosen: Path | None = None
    image: Image.Image | None = None
    lines: list[str] = []
    size = font_size
    line_height = round(font_size * line_spacing)
    widest = 0
    tried: list[str] = []
    for candidate in candidate_fonts(font, text):
        tried.append(candidate.name if candidate else "built-in")
        drawn, drawn_lines, drawn_size, drawn_lh, drawn_widest = _draw_text(
            text,
            canvas_size,
            candidate,
            font_size,
            bold,
            ink_color,
            background_color,
            align,
            valign,
            line_spacing,
            margin,
        )
        if _has_ink(drawn, background_color):
            chosen, image = candidate, drawn
            lines, size, line_height, widest = (
                drawn_lines,
                drawn_size,
                drawn_lh,
                drawn_widest,
            )
            break
        _LOGGER.warning(
            "text render: font %s drew nothing for %r; trying the next candidate",
            candidate.name if candidate else "built-in",
            text[:32],
        )

    if image is None:
        if needs_cjk(text):
            raise TextRenderError(
                "font_required", {"dirs": ", ".join(str(d) for d in FONT_DIRS)}
            )
        raise TextRenderError(
            "text_not_rendered",
            {"fonts": ", ".join(tried[:6]) or "-", "dirs": ", ".join(FONT_DIRS)},
        )
    if chosen is None:
        _LOGGER.debug("text render: using Pillow's built-in font")
    else:
        _LOGGER.debug("text render: using font %s", chosen)

    if orientation == "landscape":
        image = _visual_to_frame(image, model)

    frame = quantize(image.tobytes(), model.width, model.height, "none")
    layout = TextLayout(
        lines=tuple(lines),
        font_size=size,
        line_height=line_height,
        widest=widest,
        total_height=len(lines) * line_height,
        font=str(chosen) if chosen else None,
    )
    return frame, layout
