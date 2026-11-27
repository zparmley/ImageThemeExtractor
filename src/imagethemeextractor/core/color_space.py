"""Perceptual color space conversions (sRGB, OKLab, OKLCH) and WCAG helpers."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from imagethemeextractor.core.models import RGB

_M1_RGB_TO_LMS = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    dtype=np.float64,
)

_M2_LMS_TO_OKLAB = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ],
    dtype=np.float64,
)

_M2_INV_OKLAB_TO_LMS = np.array(
    [
        [1.0, 0.3963377774, 0.2158037573],
        [1.0, -0.1055613458, -0.0638541728],
        [1.0, -0.0894841775, -1.2914855480],
    ],
    dtype=np.float64,
)

_M1_INV_LMS_TO_RGB = np.array(
    [
        [4.0767416621, -3.3077115913, 0.2309699292],
        [-1.2684380046, 2.6097574011, -0.3413193965],
        [-0.0041960863, -0.7034186147, 1.7076147010],
    ],
    dtype=np.float64,
)


def srgb_to_linear(srgb_unit: np.ndarray) -> np.ndarray:
    """Convert normalized sRGB in [0, 1] to linear RGB."""
    arr = np.asarray(srgb_unit, dtype=np.float64)
    return np.where(arr <= 0.04045, arr / 12.92, np.power((arr + 0.055) / 1.055, 2.4))


def linear_to_srgb(linear: np.ndarray) -> np.ndarray:
    """Convert linear RGB in [0, 1] to normalized sRGB in [0, 1]."""
    arr = np.clip(np.asarray(linear, dtype=np.float64), 0.0, 1.0)
    return np.where(arr <= 0.0031308, 12.92 * arr, 1.055 * np.power(arr, 1.0 / 2.4) - 0.055)


def srgb_to_oklab(rgb: np.ndarray | Sequence[RGB] | RGB) -> np.ndarray:
    """Convert 8-bit sRGB (..., 3) to OKLab (..., 3)."""
    arr = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = srgb_to_linear(arr)
    lms = lin @ _M1_RGB_TO_LMS.T
    lms_cbrt = np.cbrt(np.maximum(lms, 0.0))
    return lms_cbrt @ _M2_LMS_TO_OKLAB.T


def oklab_to_linear_srgb(lab: np.ndarray) -> np.ndarray:
    """Convert OKLab (..., 3) directly to unclamped linear sRGB."""
    arr = np.asarray(lab, dtype=np.float64)
    lms_cbrt = arr @ _M2_INV_OKLAB_TO_LMS.T
    lms = lms_cbrt * lms_cbrt * lms_cbrt
    return lms @ _M1_INV_LMS_TO_RGB.T


def oklab_to_srgb(lab: np.ndarray) -> np.ndarray:
    """Convert OKLab (..., 3) to clipped 8-bit uint8 sRGB (..., 3)."""
    lin = oklab_to_linear_srgb(lab)
    srgb = linear_to_srgb(lin)
    return np.clip(np.rint(srgb * 255.0), 0, 255).astype(np.uint8)


def oklab_to_oklch(lab: np.ndarray) -> np.ndarray:
    """Convert OKLab (L, a, b) to OKLCH (L, C, H_rad)."""
    arr = np.asarray(lab, dtype=np.float64)
    L = arr[..., 0]
    a = arr[..., 1]
    b = arr[..., 2]
    C = np.hypot(a, b)
    H = np.arctan2(b, a)
    return np.stack([L, C, H], axis=-1)


def oklch_to_oklab(lch: np.ndarray) -> np.ndarray:
    """Convert OKLCH (L, C, H_rad) to OKLab (L, a, b)."""
    arr = np.asarray(lch, dtype=np.float64)
    L = arr[..., 0]
    C = arr[..., 1]
    H = arr[..., 2]
    a = C * np.cos(H)
    b = C * np.sin(H)
    return np.stack([L, a, b], axis=-1)


def _in_srgb_gamut(lin: np.ndarray, eps: float = 1e-6) -> bool:
    return bool(np.all(lin >= -eps) and np.all(lin <= 1.0 + eps))


def oklch_to_srgb_gamut_mapped(L: float, C: float, H: float) -> RGB:
    """Convert OKLCH scalar to valid 8-bit sRGB using chroma binary search."""
    L_clamped = max(0.0, min(1.0, float(L)))
    C_clamped = max(0.0, float(C))
    H_val = float(H)

    if L_clamped <= 1e-5:
        return (0, 0, 0)
    if L_clamped >= 1.0 - 1e-5:
        return (255, 255, 255)

    lab = np.array([L_clamped, C_clamped * math.cos(H_val), C_clamped * math.sin(H_val)])
    lin = oklab_to_linear_srgb(lab)

    if not _in_srgb_gamut(lin):
        low = 0.0
        high = C_clamped
        cos_h = math.cos(H_val)
        sin_h = math.sin(H_val)
        for _ in range(14):
            mid = 0.5 * (low + high)
            test_lab = np.array([L_clamped, mid * cos_h, mid * sin_h])
            test_lin = oklab_to_linear_srgb(test_lab)
            if _in_srgb_gamut(test_lin):
                low = mid
            else:
                high = mid
        lab = np.array([L_clamped, low * cos_h, low * sin_h])
        lin = oklab_to_linear_srgb(lab)

    srgb = linear_to_srgb(lin)
    r, g, b = np.clip(np.rint(srgb * 255.0), 0, 255).astype(int).tolist()
    return (int(r), int(g), int(b))


def rgb_to_hex(rgb: RGB) -> str:
    """Format an RGB tuple as uppercase #RRGGBB."""
    r, g, b = rgb
    return f"#{r:02X}{g:02X}{b:02X}"


def relative_luminance(rgb: RGB) -> float:
    """Compute WCAG 2.1 relative luminance in [0, 1]."""
    arr = np.array(rgb, dtype=np.float64) / 255.0
    lin = srgb_to_linear(arr)
    return float(0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2])


def wcag_contrast_ratio(rgb1: RGB, rgb2: RGB) -> float:
    """Compute WCAG 2.1 contrast ratio in [1.0, 21.0]."""
    l1 = relative_luminance(rgb1)
    l2 = relative_luminance(rgb2)
    bright, dark = (l1, l2) if l1 >= l2 else (l2, l1)
    return (bright + 0.05) / (dark + 0.05)


def oklab_distance(lab1: np.ndarray, lab2: np.ndarray) -> float:
    """Compute Euclidean distance between two OKLab vectors."""
    return float(np.linalg.norm(np.asarray(lab1, dtype=np.float64) - np.asarray(lab2, dtype=np.float64)))


def contrasting_bw(rgb: RGB) -> RGB:
    """Return near-white or near-black whichever has higher WCAG contrast."""
    light = (250, 250, 250)
    dark = (18, 18, 18)
    return light if wcag_contrast_ratio(rgb, light) >= wcag_contrast_ratio(rgb, dark) else dark
