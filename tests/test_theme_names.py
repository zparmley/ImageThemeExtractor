"""Tests for the Bias theme-name suffix helper."""

import pytest

from imagethemeextractor.core.models import ThemeBias
from imagethemeextractor.core.theme_names import apply_bias_suffix

ALL_BIASES = list(ThemeBias)


@pytest.mark.parametrize(
    ("bias", "expected"),
    [(ThemeBias.OFF, "sunset"), (ThemeBias.LIGHT, "sunset_light"), (ThemeBias.DARK, "sunset_dark")],
)
def test_plain_name_gets_suffix_for_each_bias(bias, expected) -> None:
    assert apply_bias_suffix("sunset", bias) == expected


@pytest.mark.parametrize(
    ("name", "bias", "expected"),
    [
        ("x_light", ThemeBias.DARK, "x_dark"),
        ("x_dark", ThemeBias.LIGHT, "x_light"),
        ("x_dark", ThemeBias.OFF, "x"),
        ("x_light", ThemeBias.OFF, "x"),
        ("X_DARK", ThemeBias.DARK, "X_dark"),
        ("x_light_dark", ThemeBias.LIGHT, "x_light"),
        ("x_dark_dark", ThemeBias.OFF, "x"),
        ("  padded_dark  ", ThemeBias.LIGHT, "padded_light"),
    ],
)
def test_existing_suffix_is_swapped_or_removed(name, bias, expected) -> None:
    assert apply_bias_suffix(name, bias) == expected


@pytest.mark.parametrize("name", ["", "sunset", "x_dark", "x_light_dark", "darkroom", "_dark", "Kayak Dawn"])
@pytest.mark.parametrize("bias", ALL_BIASES)
def test_idempotent(name, bias) -> None:
    once = apply_bias_suffix(name, bias)
    assert apply_bias_suffix(once, bias) == once
    assert not once.lower().endswith(("_light_dark", "_dark_dark", "_light_light", "_dark_light"))


@pytest.mark.parametrize("bias", ALL_BIASES)
@pytest.mark.parametrize("name", ["", "   ", "_dark", "_light"])
def test_empty_or_suffix_only_name_is_unchanged(name, bias) -> None:
    assert apply_bias_suffix(name, bias) == name


@pytest.mark.parametrize("name", ["darkroom", "dark_forest", "lightroom", "x_darkroom", "sunset-dark"])
def test_dark_or_light_elsewhere_is_not_stripped(name) -> None:
    assert apply_bias_suffix(name, ThemeBias.OFF) == name
    assert apply_bias_suffix(name, ThemeBias.DARK) == f"{name}_dark"
    assert apply_bias_suffix(name, ThemeBias.LIGHT) == f"{name}_light"
