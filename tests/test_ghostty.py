"""Tests for the Ghostty terminal theme export."""

import re

import pytest
from synthetic_data import make_synthetic_landscape, make_synthetic_sunset

from imagethemeextractor.core.color_space import oklab_to_oklch, srgb_to_oklab, wcag_contrast_ratio
from imagethemeextractor.core.exporters import (
    ExportFormat,
    default_export_filename,
    export_extension,
    export_file_filter,
    export_palette,
)
from imagethemeextractor.core.extractor import extract_palette
from imagethemeextractor.core.ghostty import ANSI_HUES, TEXT_CONTRAST, ghostty_colors
from imagethemeextractor.core.models import ExtractionConfig, ThemeBias
from imagethemeextractor.core.recipes import FORMAT_KEYS
from imagethemeextractor.core.theme_roles import assign_theme_roles

LINE = re.compile(r"^(palette = (\d|1[0-5])=#[0-9a-f]{6}|[a-z-]+ = #[0-9a-f]{6}|# .+)$")
KEYS = ["background", "foreground", "cursor-color", "cursor-text", "selection-background", "selection-foreground"]


def _hue_deg(rgb) -> float:
    import math

    return math.degrees(float(oklab_to_oklch(srgb_to_oklab(rgb))[2])) % 360.0


def _palettes():
    for scene in (make_synthetic_landscape(), make_synthetic_sunset()):
        for bias in (ThemeBias.DARK, ThemeBias.LIGHT, ThemeBias.OFF):
            for k in (2, 3, 6, 16):
                colors = extract_palette(scene, ExtractionConfig(num_colors=k, theme_bias=bias)).raw_colors
                yield colors, assign_theme_roles(colors, bias).role_by_index


def test_ghostty_output_shape_and_order() -> None:
    colors = [(20, 24, 36), (220, 226, 240), (230, 80, 90), (90, 200, 120)]
    out = export_palette(colors, ExportFormat.GHOSTTY, theme_name="  Night   Lake ")
    lines = out.splitlines()
    assert not out.endswith("\n")  # files add the newline; the clipboard leaves it off
    assert lines[0] == "# Night Lake"
    assert all(LINE.match(line) for line in lines), lines
    assert [line.split(" = ")[0] for line in lines[1:]] == ["palette"] * 16 + KEYS
    assert [int(line.split(" = ")[1].split("=")[0]) for line in lines[1:17]] == list(range(16))
    assert "#" not in export_palette(colors, ExportFormat.GHOSTTY).splitlines()[0][:1]


def test_ghostty_background_foreground_follow_roles() -> None:
    colors = [(240, 238, 230), (30, 30, 40), (200, 60, 70), (60, 90, 200)]
    roles = ["Text", "Background", "Accent", "Surface"]  # roles, not list order, decide
    mapped = ghostty_colors(colors, roles)
    assert mapped["background"] == (30, 30, 40)
    assert mapped["foreground"] == (240, 238, 230)
    assert mapped["selection-foreground"] == mapped["foreground"]


@pytest.mark.parametrize("colors,roles", list(_palettes()))
def test_ghostty_colors_are_legible_and_hue_ordered(colors, roles) -> None:
    mapped = ghostty_colors(colors, roles)
    bg, fg = mapped["background"], mapped["foreground"]
    palette = mapped["palette"]
    assert len(palette) == 16
    for slot, target in ANSI_HUES.items():
        normal, bright = palette[slot], palette[slot + 8]
        # Lightness can hit 0 or 1 on very saturated backgrounds; otherwise text-legible.
        assert wcag_contrast_ratio(normal, bg) >= TEXT_CONTRAST - 0.05 or normal in ((0, 0, 0), (255, 255, 255))
        assert wcag_contrast_ratio(bright, bg) >= wcag_contrast_ratio(normal, bg) - 0.05
    assert wcag_contrast_ratio(mapped["cursor-color"], bg) >= 3.0 - 0.05 or mapped["cursor-color"] == fg
    assert wcag_contrast_ratio(fg, mapped["selection-background"]) > 2.0
    assert mapped["cursor-text"] in (bg, fg)


def test_ghostty_synthesized_hues_land_in_their_slots() -> None:
    # Only greys: every ANSI color is synthesized at its target hue.
    colors = [(18, 18, 20), (235, 235, 235), (120, 120, 120)]
    palette = ghostty_colors(colors)["palette"]
    for slot, target in ANSI_HUES.items():
        d = abs(_hue_deg(palette[slot]) - target) % 360
        assert min(d, 360 - d) < 20, (slot, palette[slot])


def test_ghostty_reuses_matching_palette_colors_but_not_text() -> None:
    red = (210, 50, 60)
    pink_text = (242, 194, 220)
    colors = [(30, 4, 14), pink_text, red, (40, 120, 230)]
    roles = ["Background", "Text", "Accent", "Surface"]
    palette = ghostty_colors(colors, roles)["palette"]
    assert abs(_hue_deg(palette[1]) - _hue_deg(red)) < 3  # red slot keeps the palette's red hue
    assert pink_text not in palette[1:7]


def test_ghostty_requires_two_colors_and_file_naming() -> None:
    with pytest.raises(ValueError):
        export_palette([(0, 0, 0)], ExportFormat.GHOSTTY)
    assert export_extension(ExportFormat.GHOSTTY) == ""
    assert "Ghostty" in export_file_filter(ExportFormat.GHOSTTY)
    assert default_export_filename("Alpine Lake", ExportFormat.GHOSTTY) == "Alpine Lake"
    assert default_export_filename("", ExportFormat.GHOSTTY) == "theme"
    assert FORMAT_KEYS["ghostty"] is ExportFormat.GHOSTTY
