"""Unit tests for semantic UI theme role assignment."""

import pytest

from imagethemeextractor.core.color_space import relative_luminance, wcag_contrast_ratio
from imagethemeextractor.core.models import ThemeBias
from imagethemeextractor.core.theme_roles import (
    assign_theme_roles,
    build_theme_assignment,
    swap_theme_role,
)

FULL_8 = [
    (245, 246, 248),
    (22, 28, 36),
    (46, 108, 220),
    (232, 236, 242),
    (230, 120, 45),
    (102, 112, 128),
    (185, 194, 206),
    (250, 204, 21),
]


@pytest.mark.parametrize("k", range(2, 9))
def test_assign_theme_roles_covers_all_indices_and_legible_text(k: int) -> None:
    colors = FULL_8[:k]
    assignment = assign_theme_roles(colors)

    assert len(assignment.role_by_index) == k
    assert len(assignment.index_by_role) == k
    assert sorted(assignment.index_by_role.values()) == list(range(k))
    assert all(role != "" for role in assignment.role_by_index)

    # Background and Text should form a high-contrast pair
    assert wcag_contrast_ratio(assignment.background, assignment.text) >= 4.5


def test_swap_theme_role_and_validation() -> None:
    colors = FULL_8[:4]
    assignment = assign_theme_roles(colors)
    bg_idx = assignment.index_by_role["Background"]
    accent_idx = assignment.index_by_role["Accent"]

    # No-op swap returns same assignment
    same = swap_theme_role(assignment, colors, bg_idx, "Background")
    assert same is assignment

    # Swapping Background <-> Accent swaps both slots cleanly
    swapped = swap_theme_role(assignment, colors, bg_idx, "Accent")
    assert swapped.role_by_index[bg_idx] == "Accent"
    assert swapped.role_by_index[accent_idx] == "Background"
    assert swapped.background == colors[accent_idx]
    assert swapped.accent == colors[bg_idx]

    with pytest.raises(ValueError):
        build_theme_assignment(colors, ["Background", "Background", "Accent", "Surface"])


def test_theme_bias_light_dark_and_off() -> None:
    colors = FULL_8[:6]
    off_default = assign_theme_roles(colors)
    off_explicit = assign_theme_roles(colors, theme_bias=ThemeBias.OFF)
    assert off_explicit == off_default

    light_roles = assign_theme_roles(colors, theme_bias=ThemeBias.LIGHT)
    dark_roles = assign_theme_roles(colors, theme_bias=ThemeBias.DARK)

    assert relative_luminance(light_roles.background) > relative_luminance(dark_roles.background)
    assert relative_luminance(light_roles.text) < relative_luminance(dark_roles.text)
    assert wcag_contrast_ratio(light_roles.background, light_roles.text) >= 4.5
    assert wcag_contrast_ratio(dark_roles.background, dark_roles.text) >= 4.5
