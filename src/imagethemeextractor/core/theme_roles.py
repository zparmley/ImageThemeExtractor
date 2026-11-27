"""Semantic UI role assignment for Example Scene previews."""

from __future__ import annotations

from typing import Sequence

import numpy as np

from imagethemeextractor.core.color_space import (
    oklab_distance,
    oklab_to_oklch,
    srgb_to_oklab,
    wcag_contrast_ratio,
)
from imagethemeextractor.core.models import RGB, ThemeAssignment


def assign_theme_roles(colors: Sequence[RGB]) -> ThemeAssignment:
    """Assign semantic UI roles deterministically for 2..8 colors."""
    n = len(colors)
    if not (2 <= n <= 8):
        raise ValueError(f"Expected between 2 and 8 colors, got {n}")

    lab = srgb_to_oklab(np.array(colors, dtype=np.uint8))
    lch = oklab_to_oklch(lab)
    L_vals = lch[:, 0]
    C_vals = lch[:, 1]

    remaining = list(range(n))
    index_by_role: dict[str, int] = {}
    role_by_index = [""] * n

    def _claim(role: str, idx: int) -> None:
        remaining.remove(idx)
        index_by_role[role] = idx
        role_by_index[idx] = role

    # 1. Background: maximizes max contrast to any peer while favoring calmer chroma
    bg_idx = max(
        remaining,
        key=lambda i: (
            max(wcag_contrast_ratio(colors[i], colors[j]) for j in range(n) if j != i)
            - 1.5 * float(C_vals[i]),
            -i,
        ),
    )
    _claim("Background", bg_idx)

    # 2. Text: highest WCAG contrast against Background
    text_idx = max(
        remaining,
        key=lambda i: (wcag_contrast_ratio(colors[i], colors[bg_idx]), -i),
    )
    _claim("Text", text_idx)

    # 3. Accent: high chroma + readable contrast against Background
    if remaining:
        accent_idx = max(
            remaining,
            key=lambda i: (
                3.0 * float(C_vals[i]) + 0.25 * wcag_contrast_ratio(colors[i], colors[bg_idx]),
                -i,
            ),
        )
        _claim("Accent", accent_idx)
    else:
        accent_idx = None

    # 4. Surface: closest in lightness L to Background for subtle elevated cards
    if remaining:
        surface_idx = min(
            remaining,
            key=lambda i: (abs(float(L_vals[i]) - float(L_vals[bg_idx])), float(C_vals[i]), i),
        )
        _claim("Surface", surface_idx)
    else:
        surface_idx = None

    # 5. Accent 2: furthest perceptually from Accent + chroma bonus
    if remaining and accent_idx is not None:
        accent2_idx = max(
            remaining,
            key=lambda i: (
                oklab_distance(lab[i], lab[accent_idx]) + 0.8 * float(C_vals[i]),
                -i,
            ),
        )
        _claim("Accent 2", accent2_idx)
    else:
        accent2_idx = None

    # 6. Muted: mid-range contrast against Background (target ~3.5)
    if remaining:
        muted_idx = min(
            remaining,
            key=lambda i: (abs(wcag_contrast_ratio(colors[i], colors[bg_idx]) - 3.5), i),
        )
        _claim("Muted", muted_idx)
    else:
        muted_idx = None

    # 7. Border: closest to midpoint lightness between Background and Text
    if remaining:
        ref_l = float(L_vals[surface_idx]) if surface_idx is not None else float(L_vals[bg_idx])
        mid_l = 0.5 * (ref_l + float(L_vals[text_idx]))
        border_idx = min(
            remaining,
            key=lambda i: (abs(float(L_vals[i]) - mid_l), i),
        )
        _claim("Border", border_idx)
    else:
        border_idx = None

    # 8. Highlight: final remaining color
    if remaining:
        highlight_idx = remaining[0]
        _claim("Highlight", highlight_idx)
    else:
        highlight_idx = None

    return ThemeAssignment(
        background=colors[bg_idx],
        text=colors[text_idx],
        accent=colors[accent_idx] if accent_idx is not None else None,
        surface=colors[surface_idx] if surface_idx is not None else None,
        accent_secondary=colors[accent2_idx] if accent2_idx is not None else None,
        muted_text=colors[muted_idx] if muted_idx is not None else None,
        border=colors[border_idx] if border_idx is not None else None,
        highlight=colors[highlight_idx] if highlight_idx is not None else None,
        index_by_role=index_by_role,
        role_by_index=role_by_index,
    )
