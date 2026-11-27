"""Unit tests for semantic UI theme role assignment."""

import pytest

from imagethemeextractor.core.color_space import wcag_contrast_ratio
from imagethemeextractor.core.theme_roles import assign_theme_roles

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
