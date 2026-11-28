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
from imagethemeextractor.core.models import RGB, ThemeAssignment, ThemeBias

ROLE_ORDER: tuple[str, ...] = (
    "Background",
    "Text",
    "Accent",
    "Surface",
    "Accent 2",
    "Muted",
    "Border",
    "Highlight",
)


def active_roles_for_count(count: int) -> tuple[str, ...]:
    """Return the active semantic roles for a palette size of 2..8."""
    if not (2 <= count <= 8):
        raise ValueError(f"Expected between 2 and 8 colors, got {count}")
    return ROLE_ORDER[:count]


def build_theme_assignment(colors: Sequence[RGB], role_by_index: Sequence[str]) -> ThemeAssignment:
    """Build a ThemeAssignment from an explicit 1-to-1 role list."""
    n = len(colors)
    expected_roles = active_roles_for_count(n)
    if len(role_by_index) != n or set(role_by_index) != set(expected_roles):
        raise ValueError(
            f"role_by_index must be a permutation of {expected_roles}, got {list(role_by_index)}"
        )

    roles_list = list(role_by_index)
    index_by_role = {role: idx for idx, role in enumerate(roles_list)}

    def _color_for(role: str) -> RGB | None:
        idx = index_by_role.get(role)
        return colors[idx] if idx is not None else None

    return ThemeAssignment(
        background=colors[index_by_role["Background"]],
        text=colors[index_by_role["Text"]],
        accent=_color_for("Accent"),
        surface=_color_for("Surface"),
        accent_secondary=_color_for("Accent 2"),
        muted_text=_color_for("Muted"),
        border=_color_for("Border"),
        highlight=_color_for("Highlight"),
        index_by_role=index_by_role,
        role_by_index=roles_list,
    )


def swap_theme_role(
    assignment: ThemeAssignment,
    colors: Sequence[RGB],
    index: int,
    new_role: str,
) -> ThemeAssignment:
    """Reassign slot `index` to `new_role` by swapping with the current holder."""
    n = len(colors)
    if not (0 <= index < n):
        raise IndexError(f"Swatch index {index} out of range for {n} colors")
    if new_role not in assignment.index_by_role:
        raise ValueError(f"Role {new_role!r} is not active for {n} colors")

    current_role = assignment.role_by_index[index]
    if current_role == new_role:
        return assignment

    updated = list(assignment.role_by_index)
    other_index = assignment.index_by_role[new_role]
    updated[index] = new_role
    updated[other_index] = current_role
    return build_theme_assignment(colors, updated)


def assign_theme_roles(
    colors: Sequence[RGB],
    theme_bias: ThemeBias = ThemeBias.OFF,
) -> ThemeAssignment:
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

    max_contrast = [
        max(wcag_contrast_ratio(colors[i], colors[j]) for j in range(n) if j != i)
        for i in range(n)
    ]

    # 1. Background: maximizes contrast/calmness, biased toward light or dark when requested
    if theme_bias is ThemeBias.LIGHT:
        bg_idx = max(
            remaining,
            key=lambda i: (
                8.0 * float(L_vals[i]) + 0.5 * max_contrast[i] - 2.0 * float(C_vals[i]),
                -i,
            ),
        )
    elif theme_bias is ThemeBias.DARK:
        bg_idx = max(
            remaining,
            key=lambda i: (
                8.0 * (1.0 - float(L_vals[i])) + 0.5 * max_contrast[i] - 2.0 * float(C_vals[i]),
                -i,
            ),
        )
    else:
        bg_idx = max(
            remaining,
            key=lambda i: (max_contrast[i] - 1.5 * float(C_vals[i]), -i),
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
