"""Unit tests for sRGB <-> OKLab <-> OKLCH conversions and WCAG helpers."""

import numpy as np

from imagethemeextractor.core.color_space import (
    contrasting_bw,
    oklab_distance,
    oklab_to_oklch,
    oklab_to_srgb,
    oklch_to_oklab,
    oklch_to_srgb_gamut_mapped,
    rgb_to_hex,
    srgb_to_oklab,
    wcag_contrast_ratio,
)


def test_srgb_oklab_roundtrip_primaries_and_random() -> None:
    rng = np.random.default_rng(123)
    primaries = np.array(
        [
            [0, 0, 0],
            [255, 255, 255],
            [255, 0, 0],
            [0, 255, 0],
            [0, 0, 255],
            [255, 255, 0],
            [0, 255, 255],
            [255, 0, 255],
            [128, 128, 128],
        ],
        dtype=np.uint8,
    )
    random_colors = rng.integers(0, 256, size=(100, 3), dtype=np.uint8)
    samples = np.vstack([primaries, random_colors])

    lab = srgb_to_oklab(samples)
    lch = oklab_to_oklch(lab)
    lab_back = oklch_to_oklab(lch)
    rgb_back = oklab_to_srgb(lab_back)

    max_err = np.max(np.abs(samples.astype(int) - rgb_back.astype(int)))
    assert max_err <= 1


def test_oklch_gamut_mapping_always_in_bounds() -> None:
    for L in (0.0, 0.15, 0.5, 0.85, 1.0):
        for C in (0.0, 0.1, 0.3, 0.6):
            for H in np.linspace(-np.pi, np.pi, 9):
                r, g, b = oklch_to_srgb_gamut_mapped(L, C, float(H))
                assert 0 <= r <= 255
                assert 0 <= g <= 255
                assert 0 <= b <= 255


def test_wcag_contrast_and_hex() -> None:
    assert abs(wcag_contrast_ratio((0, 0, 0), (255, 255, 255)) - 21.0) < 0.05
    assert abs(wcag_contrast_ratio((120, 120, 120), (120, 120, 120)) - 1.0) < 1e-6
    assert rgb_to_hex((10, 255, 0)) == "#0AFF00"
    assert contrasting_bw((15, 15, 15)) == (250, 250, 250)
    assert contrasting_bw((245, 245, 245)) == (18, 18, 18)
    assert oklab_distance(srgb_to_oklab((0, 0, 0)), srgb_to_oklab((255, 255, 255))) > 0.9
