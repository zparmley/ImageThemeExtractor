"""Semantic UI role assignment for Example Scene previews."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from imagethemeextractor.core.color_space import (
    oklab_distance,
    oklab_to_oklch,
    srgb_to_oklab,
    wcag_contrast_ratio,
)
from imagethemeextractor.core.models import (
    MAX_COLORS,
    MIN_COLORS,
    RGB,
    TERMINAL_SLOT_COUNT,
    ExtractionDriver,
    ThemeAssignment,
    ThemeBias,
)

ROLE_ORDER: tuple[str, ...] = (
    "Background",
    "Text",
    "Accent",
    "Surface",
    "Accent 2",
    "Muted",
    "Border",
    "Highlight",
    "Accent 3",
    "Surface 2",
    "Divider",
    "Shadow",
    "Accent 4",
    "Surface 3",
    "Muted 2",
    "Border 2",
)
if len(ROLE_ORDER) != MAX_COLORS:
    raise RuntimeError(f"ROLE_ORDER length ({len(ROLE_ORDER)}) must match MAX_COLORS ({MAX_COLORS})")


ANSI_NAMES: tuple[str, ...] = ("Black", "Red", "Green", "Yellow", "Blue", "Magenta", "Cyan", "White")
# Terminal slots in swatch order: these are fixed slots, not swappable roles.
TERMINAL_ROLES: tuple[str, ...] = (
    "Background",
    "Foreground",
    *ANSI_NAMES,
    *(f"Bright {name}" for name in ANSI_NAMES),
    "Cursor",
    "Cursor Text",
    "Selection Background",
    "Selection Foreground",
)
if len(TERMINAL_ROLES) != TERMINAL_SLOT_COUNT:
    raise RuntimeError("TERMINAL_ROLES must match TERMINAL_SLOT_COUNT")


def is_terminal_roles(roles: Sequence[str] | None) -> bool:
    """True when `roles` are the terminal slots (in any order)."""
    return roles is not None and len(roles) == len(TERMINAL_ROLES) and set(roles) == set(TERMINAL_ROLES)


def expected_roles(num_colors: int, driver: ExtractionDriver) -> tuple[str, ...]:
    """Roles a palette must carry: terminal slots for the terminal driver, else UI roles."""
    if driver is ExtractionDriver.TERMINAL:
        return TERMINAL_ROLES
    return active_roles_for_count(num_colors)


def active_roles_for_count(count: int) -> tuple[str, ...]:
    """Return the active semantic roles for a palette size of 2..16."""
    if not (MIN_COLORS <= count <= MAX_COLORS):
        raise ValueError(f"Expected between {MIN_COLORS} and {MAX_COLORS} colors, got {count}")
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
        accent_tertiary=_color_for("Accent 3"),
        surface_secondary=_color_for("Surface 2"),
        divider=_color_for("Divider"),
        shadow=_color_for("Shadow"),
        accent_quaternary=_color_for("Accent 4"),
        surface_tertiary=_color_for("Surface 3"),
        muted_secondary=_color_for("Muted 2"),
        border_secondary=_color_for("Border 2"),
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


def _min_cost_assignment(cost_matrix: list[list[float]]) -> list[int]:
    """Return exact minimum-cost column permutation for rows 0..m-1 (m <= 8).

    Ties break deterministically by preferring smaller column indices in row order.
    """
    m = len(cost_matrix)
    if m == 0:
        return []
    dp: dict[int, tuple[float, tuple[int, ...]]] = {0: (0.0, ())}
    for row in range(m):
        next_dp: dict[int, tuple[float, tuple[int, ...]]] = {}
        row_costs = cost_matrix[row]
        for mask, (cur_cost, cols) in dp.items():
            for col in range(m):
                bit = 1 << col
                if mask & bit:
                    continue
                nmask = mask | bit
                cand = (cur_cost + row_costs[col], cols + (col,))
                prev = next_dp.get(nmask)
                if prev is None or cand < prev:
                    next_dp[nmask] = cand
        dp = next_dp
    return list(dp[(1 << m) - 1][1])


def _extended_role_cost_matrix(
    ext_roles: Sequence[str],
    candidates: Sequence[int],
    colors: Sequence[RGB],
    lab: np.ndarray,
    L_vals: np.ndarray,
    C_vals: np.ndarray,
    bg_idx: int,
    text_idx: int,
    surface_idx: int,
    muted_idx: int,
    accent_indices: Sequence[int],
    theme_bias: ThemeBias,
) -> list[list[float]]:
    """Build role x candidate cost matrix for joint assignment of roles 9..16."""
    bg_l = float(L_vals[bg_idx])
    ref_surface_rgb = colors[surface_idx]
    muted_cr = wcag_contrast_ratio(colors[muted_idx], colors[bg_idx])
    target_m2 = min(2.4, max(1.3, 0.75 * muted_cr))
    log_m1 = math.log2(max(1.0, muted_cr))
    log_m2_target = math.log2(max(1.0, target_m2))
    log_div_target = math.log2(1.5)
    mid_l = 0.5 * (float(L_vals[surface_idx]) + float(L_vals[text_idx]))
    is_dark_bg = (theme_bias is ThemeBias.DARK) or (theme_bias is ThemeBias.OFF and bg_l < 0.5)

    cost_matrix: list[list[float]] = []
    for role in ext_roles:
        row: list[float] = []
        for idx in candidates:
            li = float(L_vals[idx])
            ci = float(C_vals[idx])
            dl_bg = abs(li - bg_l)
            cr_bg = wcag_contrast_ratio(colors[idx], colors[bg_idx])
            cr_surf = wcag_contrast_ratio(colors[idx], ref_surface_rgb)
            log_cr_bg = math.log2(max(1.0, cr_bg))
            log_cr_surf = math.log2(max(1.0, cr_surf))
            min_acc_d = min(oklab_distance(lab[idx], lab[a]) for a in accent_indices)

            if role == "Surface 2":
                cost = 12.2 * dl_bg + 20.0 * max(0.0, dl_bg - 0.25) + 1.5 * ci
            elif role == "Surface 3":
                cost = 11.8 * dl_bg + 20.0 * max(0.0, dl_bg - 0.25) + 1.5 * ci
            elif role == "Divider":
                cost = 2.0 * abs(log_cr_surf - log_div_target) + 0.8 * ci
            elif role == "Muted 2":
                cost = (
                    4.0 * abs(log_cr_bg - log_m2_target)
                    + 15.0 * max(0.0, log_cr_bg - log_m1)
                    + 1.0 * ci
                )
            elif role == "Shadow":
                cost = (2.5 * (1.0 - li) if is_dark_bg else 2.5 * li) + 0.8 * ci
            elif role == "Accent 3":
                cost = -3.2 * ci - 1.2 * min_acc_d
            elif role == "Accent 4":
                cost = -2.8 * ci - 1.2 * min_acc_d
            else:  # Border 2
                cost = 1.5 * abs(li - mid_l) + 0.6 * ci
            row.append(cost)
        cost_matrix.append(row)
    return cost_matrix


def assign_theme_roles(
    colors: Sequence[RGB],
    theme_bias: ThemeBias = ThemeBias.OFF,
) -> ThemeAssignment:
    """Assign semantic UI roles deterministically for 2..16 colors."""
    n = len(colors)
    if not (MIN_COLORS <= n <= MAX_COLORS):
        raise ValueError(f"Expected between {MIN_COLORS} and {MAX_COLORS} colors, got {n}")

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

    # 8. Highlight: high chroma & luminous remaining color (sole color when n == 8)
    if remaining:
        highlight_idx = max(
            remaining,
            key=lambda i: (float(C_vals[i]) * (0.5 + float(L_vals[i])) + 0.1 * float(L_vals[i]), -i),
        )
        _claim("Highlight", highlight_idx)

    # 9..16: Joint minimum-cost bipartite matching so tightly constrained surface/muted
    # roles are not starved by earlier greedy picks.
    if remaining:
        assert surface_idx is not None
        assert muted_idx is not None
        assert accent_idx is not None
        assert accent2_idx is not None
        ext_roles = ROLE_ORDER[8:n]
        candidates = list(remaining)
        cost_matrix = _extended_role_cost_matrix(
            ext_roles=ext_roles,
            candidates=candidates,
            colors=colors,
            lab=lab,
            L_vals=L_vals,
            C_vals=C_vals,
            bg_idx=bg_idx,
            text_idx=text_idx,
            surface_idx=surface_idx,
            muted_idx=muted_idx,
            accent_indices=[accent_idx, accent2_idx],
            theme_bias=theme_bias,
        )
        for role, col in zip(ext_roles, _min_cost_assignment(cost_matrix)):
            _claim(role, candidates[col])

    return build_theme_assignment(colors, role_by_index)
