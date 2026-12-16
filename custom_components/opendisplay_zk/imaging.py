"""Image pipeline: any picture -> 4-colour 2 bpp frame for the panel.

The panel accepts exactly ``width * height / 4`` bytes at 2 bits per pixel,
most significant bits first, one row after another, with the palette
``0 = black, 1 = white, 2 = yellow, 3 = red``.

No Home Assistant imports here either: the service layer runs this in an
executor, and the tests exercise it directly with Pillow.
"""

from __future__ import annotations

import io
from typing import Final

from PIL import Image, ImageOps

from .protocol import Model

# Palette in transmission order.  The values match ``toolbox/index.html`` and
# ``cal_page.c`` (INK_BLACK/WHITE/YELLOW/RED).
PALETTE: Final[tuple[tuple[int, int, int], ...]] = (
    (0, 0, 0),  # 0 black
    (255, 255, 255),  # 1 white
    (255, 255, 0),  # 2 yellow
    (200, 0, 0),  # 3 red
)

DITHER_MODES: Final[tuple[str, ...]] = (
    "none",
    "ordered",
    "floyd-steinberg",
    "burkes",
    "atkinson",
    "stucki",
)
FIT_MODES: Final[tuple[str, ...]] = ("contain", "cover", "stretch")

# 4x4 Bayer matrix scaled to [-0.5, 0.5) * amplitude, like the web client.
_BAYER: Final[tuple[tuple[float, ...], ...]] = tuple(
    tuple(((value + 0.5) / 16.0 - 0.5) for value in row)
    for row in ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
)

_KERNELS: Final[dict[str, tuple[tuple[int, int, float], ...]]] = {
    "floyd-steinberg": (
        (1, 0, 7 / 16),
        (-1, 1, 3 / 16),
        (0, 1, 5 / 16),
        (1, 1, 1 / 16),
    ),
    "burkes": (
        (1, 0, 8 / 32),
        (2, 0, 4 / 32),
        (-2, 1, 2 / 32),
        (-1, 1, 4 / 32),
        (0, 1, 8 / 32),
        (1, 1, 4 / 32),
        (2, 1, 2 / 32),
    ),
    "stucki": (
        (1, 0, 8 / 42),
        (2, 0, 4 / 42),
        (-2, 1, 2 / 42),
        (-1, 1, 4 / 42),
        (0, 1, 8 / 42),
        (1, 1, 4 / 42),
        (2, 1, 2 / 42),
        (-2, 2, 1 / 42),
        (-1, 2, 2 / 42),
        (0, 2, 4 / 42),
        (1, 2, 2 / 42),
        (2, 2, 1 / 42),
    ),
    "atkinson": (
        (1, 0, 1 / 8),
        (2, 0, 1 / 8),
        (-1, 1, 1 / 8),
        (0, 1, 1 / 8),
        (1, 1, 1 / 8),
        (0, 2, 1 / 8),
    ),
}


def _clamp(value: float) -> int:
    if value <= 0:
        return 0
    if value >= 255:
        return 255
    return int(value + 0.5)


def _nearest(red: float, green: float, blue: float) -> int:
    """Nearest palette entry by squared RGB distance."""
    best = 0
    best_distance = 1 << 30
    for index, (pr, pg, pb) in enumerate(PALETTE):
        distance = (red - pr) ** 2 + (green - pg) ** 2 + (blue - pb) ** 2
        if distance < best_distance:
            best_distance = distance
            best = index
    return best


def load_image(source: bytes | bytearray) -> Image.Image:
    """Decode image bytes and honour the EXIF orientation."""
    with Image.open(io.BytesIO(bytes(source))) as image:
        image.load()
        return ImageOps.exif_transpose(image).convert("RGB")


def _fit(image: Image.Image, width: int, height: int, fit: str) -> Image.Image:
    """Scale and place ``image`` on a white ``width`` x ``height`` canvas."""
    target = Image.new("RGB", (width, height), PALETTE[1])
    if fit == "stretch":
        return image.resize((width, height), Image.Resampling.LANCZOS)
    scale = (
        max(width / image.width, height / image.height)
        if fit == "cover"
        else min(width / image.width, height / image.height)
    )
    resized = image.resize(
        (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
        Image.Resampling.LANCZOS,
    )
    left = (width - resized.width) // 2
    top = (height - resized.height) // 2
    if fit == "cover":
        # Centre crop to the panel.
        resized = resized.crop(
            (
                max(0, (resized.width - width) // 2),
                max(0, (resized.height - height) // 2),
                max(0, (resized.width - width) // 2) + width,
                max(0, (resized.height - height) // 2) + height,
            )
        )
        return resized
    target.paste(resized, (left, top))
    return target


def quantize(
    pixels: bytes, width: int, height: int, dither: str = "floyd-steinberg"
) -> bytes:
    """Map RGB pixels to a 2 bpp, MSB-first, row-major frame."""
    if dither not in DITHER_MODES:
        raise ValueError(f"unknown dither mode: {dither!r}")
    if len(pixels) != width * height * 3:
        raise ValueError(
            f"pixel buffer is {len(pixels)} bytes, expected {width * height * 3}"
        )

    out = bytearray((width * height + 3) // 4)
    kernel = _KERNELS.get(dither)
    errors = [0.0] * (width * height * 3) if kernel else None

    for y in range(height):
        for x in range(width):
            pixel = y * width + x
            base = pixel * 3
            if errors is not None:
                red = pixels[base] + errors[base]
                green = pixels[base + 1] + errors[base + 1]
                blue = pixels[base + 2] + errors[base + 2]
            else:
                red, green, blue = pixels[base], pixels[base + 1], pixels[base + 2]
            red, green, blue = _clamp(red), _clamp(green), _clamp(blue)

            if dither == "ordered":
                offset = _BAYER[y & 3][x & 3] * 80
                red, green, blue = (
                    _clamp(red + offset),
                    _clamp(green + offset),
                    _clamp(blue + offset),
                )

            index = _nearest(red, green, blue)
            out[pixel >> 2] |= index << (6 - (pixel & 3) * 2)

            if kernel is not None and errors is not None:
                pr, pg, pb = PALETTE[index]
                dr, dg, db = red - pr, green - pg, blue - pb
                for dx, dy, factor in kernel:
                    nx = x + dx
                    ny = y + dy
                    if nx < 0 or nx >= width or ny >= height:
                        continue
                    neighbour = (ny * width + nx) * 3
                    errors[neighbour] += dr * factor
                    errors[neighbour + 1] += dg * factor
                    errors[neighbour + 2] += db * factor
    return bytes(out)


def prepare_frame(
    source: bytes | bytearray,
    model: Model,
    *,
    fit: str = "contain",
    rotation: int = 0,
    dither: str = "floyd-steinberg",
    invert: bool = False,
) -> bytes:
    """Convert arbitrary image bytes into a transmission-ready frame."""
    if fit not in FIT_MODES:
        raise ValueError(f"unknown fit mode: {fit!r}")
    if rotation not in (0, 90, 180, 270):
        raise ValueError(f"unsupported rotation: {rotation!r}")

    image = load_image(source)
    if rotation:
        image = image.rotate(-rotation, expand=True)
    if invert:
        image = ImageOps.invert(image)
    image = _fit(image, model.width, model.height, fit)
    return quantize(image.tobytes(), model.width, model.height, dither)


def frame_pixels(frame: bytes | bytearray, model: Model) -> list[int]:
    """Return the palette index of every pixel, row major."""
    data = bytes(frame)
    expected = model.image_bytes
    if len(data) != expected:
        raise ValueError(f"frame is {len(data)} bytes, expected {expected}")
    return [
        (data[pixel >> 2] >> (6 - (pixel & 3) * 2)) & 0x03
        for pixel in range(model.width * model.height)
    ]


def frame_stats(frame: bytes | bytearray, model: Model) -> dict[str, int]:
    """Count pixels per palette slot (black/white/yellow/red)."""
    counts = [0, 0, 0, 0]
    for index in frame_pixels(frame, model):
        counts[index] += 1
    return dict(zip(("black", "white", "yellow", "red"), counts, strict=True))


def frame_to_preview_jpeg(
    frame: bytes | bytearray, model: Model, quality: int = 88
) -> bytes:
    """Render the transmitted frame the way the panel shows it, as JPEG.

    The 2.13" glass is mounted in landscape and the controller draws host row 0
    at the right edge with the row axis reversed, so a host pixel (row, col)
    lands at preview (x = height - 1 - row, y = col) -- the same mapping as the
    reference web client (``toolbox/index.html``).  The 4.2" panel is 1:1.
    """
    pixels = frame_pixels(frame, model)
    preview_width, preview_height = model.preview_size
    buffer = bytearray(preview_width * preview_height * 3)

    for row in range(model.height):
        row_base = row * model.width
        for col in range(model.width):
            red, green, blue = PALETTE[pixels[row_base + col]]
            if model.key == "21":
                target = (col * preview_width + (model.height - 1 - row)) * 3
            else:
                target = (row * preview_width + col) * 3
            buffer[target] = red
            buffer[target + 1] = green
            buffer[target + 2] = blue

    image = Image.frombytes("RGB", (preview_width, preview_height), bytes(buffer))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=quality)
    return out.getvalue()
