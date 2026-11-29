"""Deterministic synthetic image and palette generators for automated tests."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from imagethemeextractor.core.color_space import oklch_to_srgb_gamut_mapped
from imagethemeextractor.core.models import MAX_COLORS, MIN_COLORS, RGB


def make_synthetic_landscape(width: int = 240, height: int = 160, seed: int = 7) -> Image.Image:
    """Create a synthetic outdoor mountain-lake-kayak scene with varied tones and an accent."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width]
    nx = xx / max(1, width - 1)
    ny = yy / max(1, height - 1)

    arr = np.zeros((height, width, 3), dtype=np.float64)

    # Pale sky gradient in upper region
    sky_r = 216.0 - 22.0 * ny
    sky_g = 223.0 - 18.0 * ny
    sky_b = 232.0 - 14.0 * ny
    arr[:, :, 0] = sky_r
    arr[:, :, 1] = sky_g
    arr[:, :, 2] = sky_b

    # Mountain forest ridge across middle band
    ridge_top = 0.22 + 0.14 * np.sin(nx * math.pi * 1.4 + 0.4) + 0.04 * np.cos(nx * 13.0)
    water_line = 0.56
    mountain_mask = (ny >= ridge_top) & (ny < water_line)
    slope_t = np.clip((ny - ridge_top) / np.maximum(0.05, water_line - ridge_top), 0.0, 1.0)
    arr[mountain_mask, 0] = 34.0 + 46.0 * slope_t[mountain_mask]
    arr[mountain_mask, 1] = 62.0 + 58.0 * slope_t[mountain_mask]
    arr[mountain_mask, 2] = 36.0 + 22.0 * slope_t[mountain_mask]

    # Rippled slate-blue lake water below ridge
    water_mask = ny >= water_line
    ripple = 16.0 * np.sin(ny * 75.0 + nx * 9.0)
    arr[water_mask, 0] = 62.0 + 24.0 * ny[water_mask] + ripple[water_mask]
    arr[water_mask, 1] = 84.0 + 26.0 * ny[water_mask] + ripple[water_mask]
    arr[water_mask, 2] = 96.0 + 24.0 * ny[water_mask] + ripple[water_mask]

    # Bright chartreuse kayak bow + dark deck strap in lower-right/center foreground
    kayak_center_x = 0.58
    half_width = np.maximum(0.0, (ny - 0.72) * 0.48)
    kayak_mask = (ny >= 0.72) & (np.abs(nx - kayak_center_x) <= half_width)
    arr[kayak_mask, 0] = 218.0
    arr[kayak_mask, 1] = 234.0
    arr[kayak_mask, 2] = 52.0

    hatch_mask = (ny >= 0.86) & (np.abs(nx - kayak_center_x) <= half_width * 0.42)
    arr[hatch_mask, 0] = 36.0
    arr[hatch_mask, 1] = 40.0
    arr[hatch_mask, 2] = 44.0

    noise = rng.normal(0.0, 3.0, size=arr.shape)
    uint8_arr = np.clip(np.rint(arr + noise), 0, 255).astype(np.uint8)
    return Image.fromarray(uint8_arr, mode="RGB")


def make_synthetic_sunset(width: int = 200, height: int = 140, seed: int = 11) -> Image.Image:
    """Create a synthetic warm sunset gradient scene with dark silhouette foreground."""
    rng = np.random.default_rng(seed)
    yy, _ = np.mgrid[0:height, 0:width]
    ny = yy / max(1, height - 1)

    arr = np.zeros((height, width, 3), dtype=np.float64)
    # Piecewise vertical gradient from deep indigo -> coral -> golden horizon -> dark ground
    t_sky = np.clip(ny / 0.78, 0.0, 1.0)
    arr[:, :, 0] = 22.0 + 225.0 * np.power(t_sky, 0.85)
    arr[:, :, 1] = 26.0 + 162.0 * np.power(t_sky, 1.5)
    arr[:, :, 2] = 74.0 + 82.0 * np.sin(t_sky * math.pi) - 20.0 * t_sky

    ground_mask = ny >= 0.78
    arr[ground_mask, 0] = 20.0
    arr[ground_mask, 1] = 18.0
    arr[ground_mask, 2] = 28.0

    noise = rng.normal(0.0, 2.0, size=arr.shape)
    uint8_arr = np.clip(np.rint(arr + noise), 0, 255).astype(np.uint8)
    return Image.fromarray(uint8_arr, mode="RGB")


def make_synthetic_reference_palettes(k: int, count: int = 24) -> list[list[RGB]]:
    """Generate deterministic synthetic OKLCH palettes of size `k` in 2..16."""
    if not (MIN_COLORS <= k <= MAX_COLORS):
        raise ValueError(f"k must be between {MIN_COLORS} and {MAX_COLORS}, got {k}")

    rng = np.random.default_rng(1000 + k)
    palettes: list[list[RGB]] = []

    for idx in range(count):
        base_h = float(rng.uniform(-math.pi, math.pi))
        mode = idx % 3
        palette: list[RGB] = []

        if mode == 0:
            # Tonal ramp along a single hue family
            ls = np.linspace(0.20, 0.90, k)
            chroma = float(rng.uniform(0.07, 0.14))
            for l_val in ls:
                palette.append(oklch_to_srgb_gamut_mapped(float(l_val), chroma, base_h))
        elif mode == 1:
            # Analogous palette across a gentle hue arc
            ls = np.linspace(0.24, 0.88, k)
            hs = base_h + np.linspace(-0.45, 0.45, k)
            for l_val, h_val in zip(ls, hs):
                chroma = float(rng.uniform(0.08, 0.16))
                palette.append(oklch_to_srgb_gamut_mapped(float(l_val), chroma, float(h_val)))
        else:
            # High-contrast UI theme palette with dark/light anchors and hue-spaced accents
            ls = np.linspace(0.18, 0.92, k)
            rng.shuffle(ls)
            for slot, l_val in enumerate(ls):
                h_val = base_h + (2.0 * math.pi * slot) / max(2, k)
                chroma = 0.02 if slot in (0, 1) and k >= 4 else float(rng.uniform(0.11, 0.20))
                palette.append(oklch_to_srgb_gamut_mapped(float(l_val), chroma, float(h_val)))

        palettes.append(palette)

    return palettes
