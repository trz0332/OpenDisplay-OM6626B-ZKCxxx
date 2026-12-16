"""Image pipeline tests: geometry, packing order, palette and preview."""

from __future__ import annotations

import io

from PIL import Image
import pytest

from custom_components.opendisplay_zk import protocol as od
from custom_components.opendisplay_zk.imaging import (
    PALETTE,
    frame_pixels,
    frame_stats,
    frame_to_preview_jpeg,
    prepare_frame,
    quantize,
)


def _solid(color: tuple[int, int, int], size: tuple[int, int] = (32, 32)) -> bytes:
    image = Image.new("RGB", size, color)
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


# ---------------------------------------------------------------------------
# Packing
# ---------------------------------------------------------------------------
def test_quantize_packs_msb_first() -> None:
    # Four pixels in one row: white(1), black(0), yellow(2), red(3)
    pixels = bytes(
        PALETTE[1] + PALETTE[0] + PALETTE[2] + PALETTE[3]
    )
    assert quantize(pixels, 4, 1, "none") == bytes((0b01001011,))  # 0x4B


def test_quantize_requires_exact_buffer() -> None:
    with pytest.raises(ValueError):
        quantize(b"\x00\x00\x00", 4, 1)


def test_quantize_rejects_unknown_dither() -> None:
    with pytest.raises(ValueError):
        quantize(bytes(12), 2, 2, "nope")


@pytest.mark.parametrize(
    ("color", "expected"),
    [
        ((0, 0, 0), 0x00),
        ((255, 255, 255), 0x55),
        ((255, 255, 0), 0xAA),
        ((200, 0, 0), 0xFF),
    ],
)
def test_solid_colours_pack_to_known_bytes(
    color: tuple[int, int, int], expected: int
) -> None:
    frame = prepare_frame(_solid(color), od.MODEL_21, fit="stretch", dither="none")
    assert frame == bytes((expected,)) * od.MODEL_21.image_bytes


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------
def test_frame_sizes_match_panels() -> None:
    assert len(prepare_frame(_solid((255, 255, 255)), od.MODEL_21)) == 7625
    assert len(prepare_frame(_solid((255, 255, 255)), od.MODEL_42)) == 30000


def test_prepare_frame_rejects_bad_rotation() -> None:
    with pytest.raises(ValueError):
        prepare_frame(_solid((0, 0, 0)), od.MODEL_21, rotation=45)


def test_prepare_frame_rejects_bad_fit() -> None:
    with pytest.raises(ValueError):
        prepare_frame(_solid((0, 0, 0)), od.MODEL_21, fit="squish")


def test_contain_letterboxes_wide_image() -> None:
    # A 200x10 black strip on a 122x250 portrait panel: contain leaves the top
    # of the frame white.
    frame = prepare_frame(_solid((0, 0, 0), (200, 10)), od.MODEL_21, fit="contain")
    pixels = frame_pixels(frame, od.MODEL_21)
    assert pixels[0] == 1  # top-left white
    middle_row = od.MODEL_21.width * (od.MODEL_21.height // 2 - 1)
    assert any(pixels[middle_row + x] == 0 for x in range(od.MODEL_21.width))


def test_cover_fills_the_panel() -> None:
    frame = prepare_frame(_solid((0, 0, 0)), od.MODEL_21, fit="cover")
    assert set(frame_pixels(frame, od.MODEL_21)) == {0}


def test_rotation_swaps_orientation() -> None:
    # A black top half of a 250x122 landscape picture becomes the left half
    # after a 90 degree rotation on a portrait panel.
    image = Image.new("RGB", (250, 122), PALETTE[1])
    image.paste(Image.new("RGB", (250, 61), PALETTE[0]), (0, 0))
    out = io.BytesIO()
    image.save(out, format="PNG")
    data = out.getvalue()

    unrotated = prepare_frame(data, od.MODEL_21, fit="stretch", dither="none")
    rotated = prepare_frame(
        data, od.MODEL_21, fit="stretch", rotation=90, dither="none"
    )
    assert unrotated != rotated
    assert frame_stats(unrotated, od.MODEL_21) == frame_stats(rotated, od.MODEL_21)


def test_invert_swaps_black_and_white() -> None:
    black = prepare_frame(_solid((0, 0, 0)), od.MODEL_21, fit="stretch", dither="none")
    inverted = prepare_frame(_solid((0, 0, 0)), od.MODEL_21, fit="stretch", dither="none", invert=True)
    assert frame_stats(black, od.MODEL_21)["black"] == 122 * 250
    assert frame_stats(inverted, od.MODEL_21)["white"] == 122 * 250


def test_dithering_produces_more_than_one_ink() -> None:
    # A mid-grey field has to be approximated by mixing inks when dithering.
    frame = prepare_frame(_solid((128, 128, 128)), od.MODEL_21, dither="burkes")
    stats = frame_stats(frame, od.MODEL_21)
    assert sum(1 for value in stats.values() if value) >= 2


# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------
def test_preview_size_and_orientation() -> None:
    frame = prepare_frame(_solid((255, 255, 255)), od.MODEL_21)
    preview = Image.open(io.BytesIO(frame_to_preview_jpeg(frame, od.MODEL_21)))
    assert preview.size == (250, 122)

    frame42 = prepare_frame(_solid((255, 255, 255)), od.MODEL_42)
    preview42 = Image.open(io.BytesIO(frame_to_preview_jpeg(frame42, od.MODEL_42)))
    assert preview42.size == (400, 300)


def test_preview_maps_panel_origin_to_top_right() -> None:
    # A black block at the panel origin (row 0, col 0) is drawn at the top-right
    # of the landscape 2.13" preview: x = 249 - row, y = col.
    width, height = od.MODEL_21.width, od.MODEL_21.height
    pixels = bytearray(bytes(PALETTE[1]) * (width * height))
    for row in range(20):
        for col in range(20):
            base = (row * width + col) * 3
            pixels[base : base + 3] = bytes(PALETTE[0])
    frame = quantize(bytes(pixels), width, height, "none")

    preview = Image.open(io.BytesIO(frame_to_preview_jpeg(frame, od.MODEL_21))).convert(
        "RGB"
    )
    assert preview.size == (250, 122)
    # Centre of the block; JPEG smears single pixels, so sample inside it.
    assert preview.getpixel((height - 10, 10))[0] < 60
    assert preview.getpixel((10, 10)) == PALETTE[1]
