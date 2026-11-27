"""Post-extraction perceptual OKLCH palette modifiers."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from imagethemeextractor.core.color_space import (
    oklab_to_oklch,
    oklch_to_srgb_gamut_mapped,
    srgb_to_oklab,
)
from imagethemeextractor.core.models import ModifierConfig, RGB


def apply_modifiers(colors: Sequence[RGB], config: ModifierConfig) -> list[RGB]:
    """Apply Warmth, Saturation, Lightness, and Depth adjustments in OKLCH space."""
    if not colors:
        return []
    if config.is_identity():
        return list(colors)

    lab = srgb_to_oklab(np.array(colors, dtype=np.uint8)).astype(np.float64)
    L = lab[:, 0].copy()
    a = lab[:, 1].copy()
    b = lab[:, 2].copy()

    # 1. Warmth shift in OKLab (attenuated near black/white extremes)
    if abs(config.warmth) > 1e-9:
        mid = np.sin(math.pi * np.clip(L, 0.0, 1.0))
        a = a + 0.025 * config.warmth * mid
        b = b + 0.065 * config.warmth * mid

    lch = oklab_to_oklch(np.stack([L, a, b], axis=-1))
    L_mod = lch[:, 0].copy()
    C_mod = lch[:, 1].copy()
    H_mod = lch[:, 2].copy()

    # 2. Saturation / Chroma scaling
    if abs(config.saturation) > 1e-9:
        C_mod = np.maximum(0.0, C_mod * (1.0 + config.saturation))

    # 3. Lightness / Weight shift (smooth non-clipping)
    if abs(config.lightness) > 1e-9:
        if config.lightness > 0.0:
            L_mod = L_mod + (1.0 - L_mod) * 0.45 * config.lightness
        else:
            L_mod = L_mod + L_mod * 0.45 * config.lightness

    # 4. Depth / Contrast expansion around palette mean lightness
    if abs(config.depth) > 1e-9:
        l_mean = float(np.mean(L_mod))
        scale = 2.0 ** (0.85 * config.depth)
        L_mod = np.clip(l_mean + (L_mod - l_mean) * scale, 0.03, 0.97)

    return [
        oklch_to_srgb_gamut_mapped(float(L_mod[i]), float(C_mod[i]), float(H_mod[i]))
        for i in range(len(colors))
    ]
