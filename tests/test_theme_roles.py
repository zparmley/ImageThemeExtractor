"""Unit tests for semantic UI theme role assignment."""

import pytest
from synthetic_data import (
    make_synthetic_landscape,
    make_synthetic_reference_palettes,
    make_synthetic_sunset,
)

from imagethemeextractor.core.color_space import relative_luminance, srgb_to_oklab, wcag_contrast_ratio
from imagethemeextractor.core.extractor import extract_palette
from imagethemeextractor.core.models import MAX_COLORS, MIN_COLORS, ExtractionConfig, ThemeBias
from imagethemeextractor.core.theme_roles import (
    ROLE_ORDER,
    active_roles_for_count,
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

FULL_16 = FULL_8 + [
    (155, 58, 208),
    (238, 240, 245),
    (212, 216, 224),
    (12, 15, 20),
    (20, 175, 145),
    (224, 229, 238),
    (132, 142, 158),
    (160, 170, 185),
]

_ROLE_TO_FIELD = {
    "Background": "background",
    "Text": "text",
    "Accent": "accent",
    "Surface": "surface",
    "Accent 2": "accent_secondary",
    "Muted": "muted_text",
    "Border": "border",
    "Highlight": "highlight",
    "Accent 3": "accent_tertiary",
    "Surface 2": "surface_secondary",
    "Divider": "divider",
    "Shadow": "shadow",
    "Accent 4": "accent_quaternary",
    "Surface 3": "surface_tertiary",
    "Muted 2": "muted_secondary",
    "Border 2": "border_secondary",
}


@pytest.mark.parametrize("k", range(MIN_COLORS, MAX_COLORS + 1))
def test_assign_theme_roles_covers_all_indices_and_legible_text(k: int) -> None:
    colors = FULL_16[:k]
    assignment = assign_theme_roles(colors)

    assert assignment == assign_theme_roles(colors)
    assert len(assignment.role_by_index) == k
    assert len(assignment.index_by_role) == k
    assert sorted(assignment.index_by_role.values()) == list(range(k))
    assert set(assignment.role_by_index) == set(active_roles_for_count(k))
    assert all(role != "" for role in assignment.role_by_index)

    for role, field_name in _ROLE_TO_FIELD.items():
        val = getattr(assignment, field_name)
        if role in assignment.index_by_role:
            assert val == colors[assignment.index_by_role[role]]
        else:
            assert val is None

    # Background and Text should form a high-contrast pair
    assert wcag_contrast_ratio(assignment.background, assignment.text) >= 4.5


def test_assign_theme_roles_2_to_8_unchanged_regression() -> None:
    expected_baseline = {
        2: ["Background", "Text"],
        3: ["Background", "Text", "Accent"],
        4: ["Background", "Text", "Accent", "Surface"],
        5: ["Background", "Text", "Accent", "Surface", "Accent 2"],
        6: ["Background", "Text", "Accent", "Surface", "Accent 2", "Muted"],
        7: ["Background", "Text", "Accent", "Surface", "Accent 2", "Muted", "Border"],
        8: ["Background", "Text", "Accent", "Surface", "Muted", "Border", "Highlight", "Accent 2"],
    }
    for k, expected in expected_baseline.items():
        assert assign_theme_roles(FULL_8[:k]).role_by_index == expected


def test_palette_size_bounds_reject_out_of_range() -> None:
    assert len(ROLE_ORDER) == MAX_COLORS
    for bad in (0, 1, MAX_COLORS + 1):
        with pytest.raises(ValueError):
            ExtractionConfig(num_colors=bad)
        with pytest.raises(ValueError):
            active_roles_for_count(bad)
        with pytest.raises(ValueError):
            assign_theme_roles([(i * 10, i * 10, i * 10) for i in range(max(1, bad))])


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


def test_swap_and_bias_at_16_colors() -> None:
    light_16 = assign_theme_roles(FULL_16, theme_bias=ThemeBias.LIGHT)
    dark_16 = assign_theme_roles(FULL_16, theme_bias=ThemeBias.DARK)
    assert relative_luminance(light_16.background) > relative_luminance(dark_16.background)
    assert light_16.shadow is not None and dark_16.shadow is not None
    assert relative_luminance(dark_16.shadow) > relative_luminance(light_16.shadow)

    b2_idx = light_16.index_by_role["Border 2"]
    a4_idx = light_16.index_by_role["Accent 4"]
    swapped = swap_theme_role(light_16, FULL_16, b2_idx, "Accent 4")
    assert swapped.role_by_index[b2_idx] == "Accent 4"
    assert swapped.role_by_index[a4_idx] == "Border 2"
    assert swapped.accent_quaternary == FULL_16[b2_idx]
    assert swapped.border_secondary == FULL_16[a4_idx]


def test_extended_role_invariants_at_16_colors() -> None:
    def _lightness(rgb: tuple[int, int, int]) -> float:
        return float(srgb_to_oklab(rgb)[0])

    for scene in (make_synthetic_landscape(), make_synthetic_sunset()):
        for bias in (ThemeBias.OFF, ThemeBias.LIGHT, ThemeBias.DARK):
            res = extract_palette(scene, ExtractionConfig(num_colors=MAX_COLORS, theme_bias=bias))
            a = assign_theme_roles(res.raw_colors, theme_bias=bias)
            assert a.surface_secondary is not None
            assert a.surface_tertiary is not None
            assert a.muted_text is not None
            assert a.muted_secondary is not None

            l_bg = _lightness(a.background)
            dl_s2 = abs(_lightness(a.surface_secondary) - l_bg)
            dl_s3 = abs(_lightness(a.surface_tertiary) - l_bg)
            assert dl_s2 <= 0.25
            assert dl_s3 <= 0.28
            assert dl_s2 <= dl_s3 + 1e-9

            cr_m1 = wcag_contrast_ratio(a.muted_text, a.background)
            cr_m2 = wcag_contrast_ratio(a.muted_secondary, a.background)
            assert cr_m2 <= cr_m1 + 1e-9

    for palette in make_synthetic_reference_palettes(MAX_COLORS):
        a = assign_theme_roles(palette)
        assert a.surface_secondary is not None
        assert a.surface_tertiary is not None
        assert a.muted_text is not None
        assert a.muted_secondary is not None

        l_bg = _lightness(a.background)
        assert abs(_lightness(a.surface_secondary) - l_bg) <= 0.25
        assert abs(_lightness(a.surface_tertiary) - l_bg) <= 0.30
        assert (
            wcag_contrast_ratio(a.muted_secondary, a.background)
            <= wcag_contrast_ratio(a.muted_text, a.background) + 1e-9
        )
