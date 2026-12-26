"""Smoke tests for the slot-driven terminal extraction prototype."""

import math

import numpy as np
import pytest
from PIL import Image
from synthetic_data import make_synthetic_landscape, make_synthetic_sunset

from imagethemeextractor.core.color_space import oklab_to_oklch, srgb_to_oklab, wcag_contrast_ratio
from imagethemeextractor.core.ghostty import ANSI_HUES, TEXT_CONTRAST
from imagethemeextractor.core.models import ThemeBias
from imagethemeextractor.core.slot_extraction import extract_terminal_slots


def _hue_deg(rgb) -> float:
    return math.degrees(float(oklab_to_oklch(srgb_to_oklab(rgb))[2])) % 360.0


@pytest.mark.parametrize("bias", [ThemeBias.LIGHT, ThemeBias.DARK])
@pytest.mark.parametrize("invent", ["nudge", "stats"])
def test_slots_fill_every_slot_legibly(bias, invent) -> None:
    for scene in (make_synthetic_landscape(), make_synthetic_sunset()):
        slots = extract_terminal_slots(scene, bias, invent)
        bg = slots.background.rgb
        assert len(slots.palette) == 16
        light_bg = wcag_contrast_ratio(bg, (255, 255, 255)) < wcag_contrast_ratio(bg, (0, 0, 0))
        assert light_bg == (bias is ThemeBias.LIGHT)
        assert wcag_contrast_ratio(slots.foreground.rgb, bg) >= 7.0
        for slot in ANSI_HUES:
            assert wcag_contrast_ratio(slots.palette[slot].rgb, bg) >= TEXT_CONTRAST - 0.05
        assert wcag_contrast_ratio(slots.foreground.rgb, slots.selection_background.rgb) >= 4.5 - 0.05


def test_missing_hues_are_nudged_from_the_image_and_land_on_target() -> None:
    # Only warm orange and grey: green, blue and cyan cannot be found.
    arr = np.zeros((60, 60, 3), dtype=np.uint8)
    arr[:, :30] = (230, 140, 60)
    arr[:, 30:] = (40, 40, 44)
    slots = extract_terminal_slots(Image.fromarray(arr), ThemeBias.DARK, "nudge")
    for slot in (2, 4, 6):
        assert slots.palette[slot].source == "nudged"
        d = abs(_hue_deg(slots.palette[slot].rgb) - ANSI_HUES[slot]) % 360
        assert min(d, 360 - d) <= 12


def test_greyscale_image_invents_muted_hues() -> None:
    grey = Image.new("RGB", (40, 40), (128, 128, 128))
    slots = extract_terminal_slots(grey, ThemeBias.LIGHT, "nudge")
    assert {slots.palette[s].source for s in ANSI_HUES} == {"invented"}


def _two_greens_image() -> Image.Image:
    # A large muted green and a small vivid green: the triangle should choose between them.
    arr = np.zeros((100, 100, 3), dtype=np.uint8)
    arr[:] = (30, 30, 34)
    arr[:, :50] = (96, 120, 96)  # muted, common
    arr[:12, 50:] = (40, 200, 60)  # vivid, rare
    return Image.fromarray(arr)


def test_triangle_dominant_takes_common_disparate_takes_vivid() -> None:
    from imagethemeextractor.core.models import DistributionWeights

    img = _two_greens_image()
    dom = extract_terminal_slots(img, ThemeBias.DARK, weights=DistributionWeights(1, 0, 0)).palette[2]
    disp = extract_terminal_slots(img, ThemeBias.DARK, weights=DistributionWeights(0, 1, 0)).palette[2]
    assert dom.source == disp.source == "found"
    chroma = lambda rgb: float(oklab_to_oklch(srgb_to_oklab(rgb))[1])  # noqa: E731
    assert chroma(disp.rgb) > chroma(dom.rgb) + 0.03


@pytest.mark.parametrize("bias", [ThemeBias.LIGHT, ThemeBias.DARK])
def test_ansi_colors_stay_distinct_from_each_other_and_the_foreground(bias) -> None:
    from itertools import combinations

    from imagethemeextractor.core.slot_extraction import MIN_SLOT_DISTANCE, _ok_distance

    for scene in (make_synthetic_landscape(), make_synthetic_sunset()):
        slots = extract_terminal_slots(scene, bias)
        colors = [slots.palette[s].rgb for s in ANSI_HUES] + [slots.foreground.rgb]
        assert min(_ok_distance(a, b) for a, b in combinations(colors, 2)) >= MIN_SLOT_DISTANCE - 0.005


def test_shadow_dark_candidates_are_lifted_toward_readable() -> None:
    # Only a very dark red in the image: in Light mode it must not stay near-black.
    from imagethemeextractor.core.slot_extraction import MAX_PAST_LEGIBLE

    arr = np.zeros((60, 60, 3), dtype=np.uint8)
    arr[:] = (235, 230, 225)
    arr[:, :20] = (70, 8, 12)
    slots = extract_terminal_slots(Image.fromarray(arr), ThemeBias.LIGHT)
    red = slots.palette[1].rgb
    ratio = wcag_contrast_ratio(red, slots.background.rgb)
    assert TEXT_CONTRAST - 0.05 <= ratio <= 12.0
    assert float(oklab_to_oklch(srgb_to_oklab(red))[0]) > 0.30 and MAX_PAST_LEGIBLE > 0
