"""Perceptual OKLab color-exclusion masking and mask composition helpers."""

from __future__ import annotations

from typing import Sequence

import numpy as np
from PIL import Image, ImageChops, ImageOps

from imagethemeextractor.core.color_space import (
    _M1_RGB_TO_LMS,
    _M2_LMS_TO_OKLAB,
    srgb_to_linear,
)
from imagethemeextractor.core.models import ColorExclusion

_SRGB_TO_LINEAR_F32 = srgb_to_linear(np.arange(256, dtype=np.float64) / 255.0).astype(np.float32)
_M1_F32 = _M1_RGB_TO_LMS.astype(np.float32)
_M2_F32 = _M2_LMS_TO_OKLAB.astype(np.float32)


def rgb_array_to_oklab_f32(rgb: np.ndarray) -> np.ndarray:
    """Convert uint8 RGB (..., 3) to float32 OKLab (..., 3) via LUT and matrix math."""
    arr = np.asarray(rgb, dtype=np.uint8)
    lin = _SRGB_TO_LINEAR_F32[arr]
    lms = lin @ _M1_F32.T
    lms_cbrt = np.cbrt(np.maximum(lms, np.float32(0.0)))
    return lms_cbrt @ _M2_F32.T


def build_preview_oklab(image: Image.Image, max_dim: int = 800) -> np.ndarray:
    """Return a downscaled display-oriented OKLab float32 array for live preview masking."""
    oriented = ImageOps.exif_transpose(image)
    if max(oriented.size) > max_dim:
        oriented = oriented.copy()
        oriented.thumbnail((max_dim, max_dim), Image.Resampling.NEAREST)
    if oriented.mode != "RGB":
        oriented = oriented.convert("RGB")
    arr = np.asarray(oriented, dtype=np.uint8)
    return rgb_array_to_oklab_f32(arr)


def keep_mask_from_oklab(pixels_lab: np.ndarray, exclusions: Sequence[ColorExclusion]) -> np.ndarray:
    """Return a boolean keep mask (True = keep, False = exclude) for an OKLab pixel grid."""
    keep = np.ones(pixels_lab.shape[:2], dtype=bool)
    if not exclusions:
        return keep
    targets_rgb = np.array([e.color for e in exclusions], dtype=np.uint8)
    targets_lab = rgb_array_to_oklab_f32(targets_rgb)
    for target_lab, excl in zip(targets_lab, exclusions):
        diff = pixels_lab - target_lab
        sq_dist = diff[..., 0] ** 2 + diff[..., 1] ** 2 + diff[..., 2] ** 2
        # 1e-12 tolerance absorbs 1-ULP float32 matmul differences when threshold is 0.0.
        cutoff = np.float32(max(1e-12, excl.threshold * excl.threshold))
        keep &= sq_dist > cutoff
    return keep


def build_color_exclusion_mask(
    image: Image.Image,
    exclusions: Sequence[ColorExclusion],
) -> Image.Image:
    """Return a display-oriented L mask (255 = keep, 0 = exclude) for the given exclusions."""
    oriented = ImageOps.exif_transpose(image)
    if not exclusions:
        return Image.new("L", oriented.size, 255)
    if oriented.mode != "RGB":
        oriented = oriented.convert("RGB")
    rgb = np.asarray(oriented, dtype=np.uint8)
    height, width = rgb.shape[:2]
    out = np.empty((height, width), dtype=np.uint8)
    chunk_rows = max(1, 200_000 // max(1, width))
    for y0 in range(0, height, chunk_rows):
        y1 = min(height, y0 + chunk_rows)
        chunk_lab = rgb_array_to_oklab_f32(rgb[y0:y1])
        keep_chunk = keep_mask_from_oklab(chunk_lab, exclusions)
        out[y0:y1] = np.where(keep_chunk, np.uint8(255), np.uint8(0))
    return Image.fromarray(out, mode="L")


def combine_keep_masks(*masks: Image.Image | None) -> Image.Image | None:
    """Intersect non-None L keep masks (pixel kept only if nonzero in all masks)."""
    active = [mask for mask in masks if mask is not None]
    if not active:
        return None
    combined = active[0]
    for mask in active[1:]:
        if mask.size != combined.size:
            mask = mask.resize(combined.size, Image.Resampling.NEAREST)
        combined = ImageChops.darker(combined, mask)
    return combined
