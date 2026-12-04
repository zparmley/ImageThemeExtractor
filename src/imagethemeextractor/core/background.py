"""Detect a foreground region in display-oriented image coordinates."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageOps


class NoSubjectFound(ValueError):
    """The detector could not separate a subject from its surroundings."""


def _edge_contrast(rgb: np.ndarray) -> np.ndarray:
    """Estimate local backdrop colors from opposite ends of each row and column."""
    height, width = rgb.shape[:2]
    band_x = max(1, round(width * 0.045))
    band_y = max(1, round(height * 0.045))
    smooth = cv2.GaussianBlur(rgb, (5, 5), 0)
    lab = cv2.cvtColor(smooth, cv2.COLOR_RGB2LAB).astype(np.float32)
    left = np.median(lab[:, :band_x], axis=1, keepdims=True)
    right = np.median(lab[:, -band_x:], axis=1, keepdims=True)
    top = np.median(lab[:band_y], axis=0, keepdims=True)
    bottom = np.median(lab[-band_y:], axis=0, keepdims=True)

    across = np.minimum(np.linalg.norm(lab - left, axis=2), np.linalg.norm(lab - right, axis=2))
    down = np.minimum(np.linalg.norm(lab - top, axis=2), np.linalg.norm(lab - bottom, axis=2))
    # A row with matching ends often spans a continuous sky, floor, or wall.
    return np.where(np.linalg.norm(left - right, axis=2) < 25, across, np.minimum(across, down))


def detect_foreground(image: Image.Image) -> Image.Image:
    """Return a binary L mask at the EXIF-oriented source size (white means keep)."""
    image = ImageOps.exif_transpose(image)
    if "A" in image.getbands() or "transparency" in image.info:
        alpha = image.convert("RGBA").getchannel("A")
        if alpha.getextrema()[0] == 0:
            if alpha.getbbox() is None:
                raise NoSubjectFound("The image is fully transparent.")
            return alpha.point(lambda value: 255 if value else 0)

    source_size = image.size
    image.thumbnail((500, 500), Image.Resampling.LANCZOS)
    if min(image.size) < 8:
        raise NoSubjectFound("The image is too small to identify a subject.")
    rgb = np.asarray(image.convert("RGB"))
    contrast = _edge_contrast(rgb)
    # Join small gaps within patterned subjects before scoring connected regions.
    radius = max(1, round(max(image.size) * 0.009))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1,) * 2)
    seeds = (contrast > 24).astype(np.uint8)
    gap_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    seeds = cv2.morphologyEx(seeds, cv2.MORPH_CLOSE, gap_kernel)
    seeds = cv2.morphologyEx(seeds, cv2.MORPH_OPEN, kernel)
    count, labels = cv2.connectedComponents(seeds)
    if count == 1:
        raise NoSubjectFound("No distinct subject found.")
    strength = np.bincount(labels.ravel(), weights=np.maximum(contrast - 24, 0).ravel())
    subject = (labels == (1 + np.argmax(strength[1:]))).astype(np.uint8)

    # Grow a search area around the subject. GrabCut can recover similarly
    # colored details inside it while learning the surrounding background.
    mask = np.full(rgb.shape[:2], cv2.GC_BGD, dtype=np.uint8)
    mask[cv2.dilate(subject, kernel, iterations=3) > 0] = cv2.GC_PR_BGD
    mask[cv2.dilate(subject, kernel) > 0] = cv2.GC_PR_FGD
    mask[(cv2.erode(subject, kernel) > 0) & (contrast > 12)] = cv2.GC_FGD
    mask[(contrast < 8) & (subject == 0)] = cv2.GC_BGD
    if np.count_nonzero(mask == cv2.GC_BGD) < 5 or np.count_nonzero(mask % 2) < 5:
        raise NoSubjectFound("No distinct subject found.")
    cv2.setRNGSeed(42)
    cv2.grabCut(rgb, mask, None, None, None, 4, cv2.GC_INIT_WITH_MASK)
    foreground = (mask % 2) * 255
    if not foreground.any():
        raise NoSubjectFound("No distinct subject found.")
    return Image.fromarray(foreground).resize(source_size, Image.Resampling.NEAREST)
