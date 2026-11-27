"""Unit tests for post-extraction OKLCH modifiers."""

import numpy as np

from imagethemeextractor.core.color_space import srgb_to_oklab
from imagethemeextractor.core.models import ModifierConfig
from imagethemeextractor.core.modifiers import apply_modifiers

SAMPLE_PALETTE = [
    (38, 70, 83),
    (42, 157, 143),
    (233, 196, 106),
    (231, 111, 81),
]


def test_identity_modifier_returns_exact_colors() -> None:
    out = apply_modifiers(SAMPLE_PALETTE, ModifierConfig())
    assert out == SAMPLE_PALETTE


def test_warmth_shifts_oklab_b() -> None:
    warm = apply_modifiers(SAMPLE_PALETTE, ModifierConfig(warmth=0.8))
    cool = apply_modifiers(SAMPLE_PALETTE, ModifierConfig(warmth=-0.8))
    base_b = float(np.mean(srgb_to_oklab(SAMPLE_PALETTE)[:, 2]))
    warm_b = float(np.mean(srgb_to_oklab(warm)[:, 2]))
    cool_b = float(np.mean(srgb_to_oklab(cool)[:, 2]))
    assert warm_b > base_b > cool_b


def test_saturation_zero_desaturates_to_neutral_gray() -> None:
    gray = apply_modifiers(SAMPLE_PALETTE, ModifierConfig(saturation=-1.0))
    for r, g, b in gray:
        assert max(abs(r - g), abs(g - b), abs(r - b)) <= 1


def test_lightness_shifts_mean_L() -> None:
    lighter = apply_modifiers(SAMPLE_PALETTE, ModifierConfig(lightness=0.7))
    darker = apply_modifiers(SAMPLE_PALETTE, ModifierConfig(lightness=-0.7))
    base_l = float(np.mean(srgb_to_oklab(SAMPLE_PALETTE)[:, 0]))
    light_l = float(np.mean(srgb_to_oklab(lighter)[:, 0]))
    dark_l = float(np.mean(srgb_to_oklab(darker)[:, 0]))
    assert light_l > base_l > dark_l


def test_depth_expands_and_compresses_lightness_spread() -> None:
    deep = apply_modifiers(SAMPLE_PALETTE, ModifierConfig(depth=0.9))
    flat = apply_modifiers(SAMPLE_PALETTE, ModifierConfig(depth=-0.9))
    base_std = float(np.std(srgb_to_oklab(SAMPLE_PALETTE)[:, 0]))
    deep_std = float(np.std(srgb_to_oklab(deep)[:, 0]))
    flat_std = float(np.std(srgb_to_oklab(flat)[:, 0]))
    assert deep_std > base_std > flat_std


def test_extreme_modifiers_remain_valid_srgb() -> None:
    for w in (-1.0, 1.0):
        for s in (-1.0, 1.0):
            for l_val in (-1.0, 1.0):
                for d in (-1.0, 1.0):
                    out = apply_modifiers(
                        SAMPLE_PALETTE,
                        ModifierConfig(warmth=w, saturation=s, lightness=l_val, depth=d),
                    )
                    assert len(out) == len(SAMPLE_PALETTE)
                    for r, g, b in out:
                        assert 0 <= r <= 255
                        assert 0 <= g <= 255
                        assert 0 <= b <= 255
