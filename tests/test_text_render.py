"""Text rendering tests (the toolbox 文字 feature, ported to Pillow)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
import pytest

from custom_components.opendisplay_zk import protocol as od
from custom_components.opendisplay_zk.errors import TextRenderError
from custom_components.opendisplay_zk.imaging import frame_pixels, frame_stats
from custom_components.opendisplay_zk.text_render import (
    _system_fonts,
    _visual_to_frame,
    render_text_frame,
)

SAMPLE = "OPEN DISPLAY\n9.9"


def test_frame_geometry_and_ink() -> None:
    frame, layout = render_text_frame(SAMPLE, od.MODEL_21)
    assert len(frame) == od.MODEL_21.image_bytes
    stats = frame_stats(frame, od.MODEL_21)
    assert stats["black"] > 0 and stats["white"] > 0
    assert 8 <= layout.font_size <= 28
    assert layout.line_count == 2


def test_red_ink() -> None:
    frame, _ = render_text_frame(SAMPLE, od.MODEL_21, ink="red")
    assert frame_stats(frame, od.MODEL_21)["red"] > 0


def test_white_ink_switches_to_black_background() -> None:
    frame, _ = render_text_frame(SAMPLE, od.MODEL_21, ink="white")
    stats = frame_stats(frame, od.MODEL_21)
    assert stats["white"] > 0
    assert stats["black"] > stats["white"]  # dark page, white glyphs


def test_explicit_background_is_respected() -> None:
    frame, _ = render_text_frame(
        SAMPLE, od.MODEL_21, ink="white", background="black"
    )
    stats = frame_stats(frame, od.MODEL_21)
    assert stats["white"] > 0 and stats["black"] > 0


def test_same_ink_and_background_is_rejected() -> None:
    with pytest.raises(TextRenderError):
        render_text_frame(SAMPLE, od.MODEL_21, ink="red", background="red")


def test_blank_render_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """A font that draws nothing must never be uploaded as a white frame."""
    from custom_components.opendisplay_zk import text_render

    blank = Image.new("RGB", (122, 250), (255, 255, 255))
    monkeypatch.setattr(
        text_render, "candidate_fonts", lambda *_args, **_kwargs: [None]
    )
    monkeypatch.setattr(
        text_render,
        "_draw_text",
        lambda *_args, **_kwargs: (blank, ["x"], 28, 35, 10),
    )
    with pytest.raises(TextRenderError):
        render_text_frame("hi", od.MODEL_21)


def test_icon_fonts_are_not_auto_selected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from custom_components.opendisplay_zk import text_render

    (tmp_path / "materialdesignicons-webfont.ttf").write_bytes(b"")
    (tmp_path / "DejaVuSans.ttf").write_bytes(b"")
    monkeypatch.setattr(text_render, "FONT_DIRS", (str(tmp_path),))
    names = [path.name for path in text_render._system_fonts(refresh=True)]
    assert names == ["DejaVuSans.ttf"]


def test_long_text_shrinks_to_fit() -> None:
    frame, layout = render_text_frame(
        "A VERY LONG LINE THAT MUST BE WRAPPED " * 3,
        od.MODEL_21,
        font_size=80,
    )
    assert layout.font_size < 80
    assert len(frame) == od.MODEL_21.image_bytes
    assert layout.widest <= od.MODEL_21.preview_size[0]


def test_explicit_newlines_are_kept() -> None:
    _, layout = render_text_frame("one\ntwo\nthree", od.MODEL_21)
    assert layout.lines == ("one", "two", "three")


def test_orientation_changes_the_frame() -> None:
    landscape, _ = render_text_frame(SAMPLE, od.MODEL_21, orientation="landscape")
    portrait, _ = render_text_frame(SAMPLE, od.MODEL_21, orientation="portrait")
    assert landscape != portrait


def test_4_inch_frame_size() -> None:
    frame, _ = render_text_frame(SAMPLE, od.MODEL_42)
    assert len(frame) == od.MODEL_42.image_bytes
    assert frame_stats(frame, od.MODEL_42)["black"] > 0


def test_empty_text_is_rejected() -> None:
    with pytest.raises(TextRenderError):
        render_text_frame("   \n ", od.MODEL_21)


@pytest.mark.parametrize(
    "option",
    [
        {"ink": "purple"},
        {"background": "beige"},
        {"align": "justify"},
        {"valign": "baseline"},
        {"orientation": "sideways"},
        {"line_spacing": 5.0},
    ],
)
def test_invalid_options_are_rejected(option: dict) -> None:
    with pytest.raises(TextRenderError):
        render_text_frame(SAMPLE, od.MODEL_21, **option)


def test_visual_to_frame_matches_panel_mounting() -> None:
    """The 2.13" frame is the upright view transposed and row-flipped."""
    from custom_components.opendisplay_zk.imaging import quantize

    visual = Image.new("RGB", od.MODEL_21.preview_size, (255, 255, 255))
    visual.putpixel((0, 0), (0, 0, 0))  # top-left of the upright view
    framed = _visual_to_frame(visual, od.MODEL_21)
    assert framed.size == (od.MODEL_21.width, od.MODEL_21.height)

    frame = quantize(
        framed.tobytes(), od.MODEL_21.width, od.MODEL_21.height, "none"
    )
    pixels = frame_pixels(frame, od.MODEL_21)
    # Visual (x=0, y=0) lands at frame row 249, col 0; (x=249, y=0) at row 0.
    assert pixels[(od.MODEL_21.height - 1) * od.MODEL_21.width] == 0
    assert pixels[0] == 1


@pytest.mark.skipif(not _system_fonts(), reason="no system font available")
def test_cjk_text_renders_with_a_font() -> None:
    frame, layout = render_text_frame("特价\n9.9 元", od.MODEL_21, font_size=40)
    assert layout.line_count == 2
    assert len(frame) == od.MODEL_21.image_bytes
    assert frame_stats(frame, od.MODEL_21)["black"] > 0

MSYH = Path(r"C:\Windows\Fonts\msyh.ttc")
ARIAL = Path(r"C:\Windows\Fonts\arial.ttf")


@pytest.mark.skipif(not MSYH.is_file(), reason="no CJK font on this host")
def test_cjk_with_explicit_font() -> None:
    frame, layout = render_text_frame("特价", od.MODEL_21, font=str(MSYH), font_size=40)
    assert layout.line_count == 1
    assert frame_stats(frame, od.MODEL_21)["black"] > 0


@pytest.mark.skipif(not ARIAL.is_file(), reason="no Latin font on this host")
def test_cjk_with_latin_only_font_reports_font_required() -> None:
    with pytest.raises(TextRenderError) as caught:
        render_text_frame("特价", od.MODEL_21, font=str(ARIAL))
    assert caught.value.translation_key == "font_required"


def test_describe_fonts_reports_dirs_and_fonts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from custom_components.opendisplay_zk import text_render

    (tmp_path / "materialdesignicons-webfont.ttf").write_bytes(b"")
    (tmp_path / "DejaVuSans.ttf").write_bytes(b"")
    monkeypatch.setattr(text_render, "FONT_DIRS", (str(tmp_path),))

    info = text_render.describe_fonts("hello", refresh=True)
    assert str(tmp_path) in info["dirs"]
    assert [entry["name"] for entry in info["fonts"]] == ["DejaVuSans.ttf"]
    # An empty file loads as a font that draws nothing -> exactly the symptom the
    # diagnostic is meant to expose.
    assert info["fonts"][0]["draws_text"] is False
