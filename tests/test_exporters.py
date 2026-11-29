"""Unit tests for theme-named, role-keyed clipboard palette exporters."""

import ast
import json
import re

import pytest

from imagethemeextractor.core.exporters import (
    ExportFormat,
    default_export_filename,
    export_extension,
    export_file_filter,
    export_palette,
    role_to_css_var,
    role_to_key,
)
from imagethemeextractor.core.theme_roles import ROLE_ORDER

SAMPLE = [(18, 52, 86), (255, 183, 3), (241, 250, 238), (22, 30, 42), (90, 140, 200)]
ROLES_SHUFFLED = ["Accent", "Text", "Background", "Surface", "Accent 2"]


def test_role_key_normalization() -> None:
    assert role_to_key("Background") == "background"
    assert role_to_key("Accent 2") == "accent_2"
    assert role_to_css_var("Background") == "--color-background"
    assert role_to_css_var("Accent 2") == "--color-accent-2"


def test_export_json_rgb_named_and_canonical_order() -> None:
    out = export_palette(SAMPLE, ExportFormat.JSON_RGB, roles=ROLES_SHUFFLED, theme_name="Alpine Lake")
    parsed = json.loads(out)
    assert list(parsed.keys()) == ["Alpine Lake"]
    inner = parsed["Alpine Lake"]
    assert list(inner.keys()) == ["background", "text", "accent", "surface", "accent_2"]
    assert inner == {
        "background": [241, 250, 238],
        "text": [255, 183, 3],
        "accent": [18, 52, 86],
        "surface": [22, 30, 42],
        "accent_2": [90, 140, 200],
    }


def test_export_json_hex_named() -> None:
    out = export_palette(SAMPLE, ExportFormat.JSON_HEX, roles=ROLES_SHUFFLED, theme_name="Alpine Lake")
    parsed = json.loads(out)
    assert list(parsed.keys()) == ["Alpine Lake"]
    inner = parsed["Alpine Lake"]
    assert list(inner.keys()) == ["background", "text", "accent", "surface", "accent_2"]
    for val in inner.values():
        assert re.fullmatch(r"#[0-9A-F]{6}", val)
    assert inner["accent"] == "#123456"
    assert inner["accent_2"] == "#5A8CC8"


def test_export_python_rgb_named() -> None:
    out = export_palette(SAMPLE, ExportFormat.PYTHON_RGB, roles=ROLES_SHUFFLED, theme_name="Alpine Lake")
    parsed = ast.literal_eval(out)
    assert isinstance(parsed, dict)
    assert list(parsed.keys()) == ["Alpine Lake"]
    inner = parsed["Alpine Lake"]
    assert list(inner.keys()) == ["background", "text", "accent", "surface", "accent_2"]
    assert inner["background"] == (241, 250, 238)
    assert inner["accent"] == (18, 52, 86)


def test_export_css_vars_named() -> None:
    out = export_palette(SAMPLE, ExportFormat.CSS_VARS, roles=ROLES_SHUFFLED, theme_name="Alpine Lake")
    assert out.startswith("/* Alpine Lake */\n:root {")
    assert "--color-background: #F1FAEE;" in out
    assert "--color-text: #FFB703;" in out
    assert "--color-accent: #123456;" in out
    assert "--color-surface: #161E2A;" in out
    assert "--color-accent-2: #5A8CC8;" in out


def test_export_default_theme_name_positional_fallback_and_validation() -> None:
    three = SAMPLE[:3]
    out_json = json.loads(export_palette(three, ExportFormat.JSON_RGB, theme_name="   "))
    assert out_json == {
        "theme": {
            "color_1": [18, 52, 86],
            "color_2": [255, 183, 3],
            "color_3": [241, 250, 238],
        }
    }
    out_css = export_palette(three, ExportFormat.CSS_VARS)
    assert out_css.startswith("/* theme */\n:root {")
    assert "--color-1: #123456;" in out_css
    assert "--color-2: #FFB703;" in out_css
    assert "--color-3: #F1FAEE;" in out_css

    assert ast.literal_eval(export_palette([], ExportFormat.PYTHON_RGB, theme_name="Empty")) == {"Empty": {}}

    with pytest.raises(ValueError):
        export_palette(three, ExportFormat.JSON_HEX, roles=["Background", "Text"])


def test_export_filenames_extensions_and_filters() -> None:
    assert export_extension(ExportFormat.JSON_RGB) == ".json"
    assert export_extension(ExportFormat.JSON_HEX) == ".json"
    assert export_extension(ExportFormat.PYTHON_RGB) == ".py"
    assert export_extension(ExportFormat.CSS_VARS) == ".css"

    assert "*.json" in export_file_filter(ExportFormat.JSON_RGB)
    assert "*.py" in export_file_filter(ExportFormat.PYTHON_RGB)
    assert "*.css" in export_file_filter(ExportFormat.CSS_VARS)

    assert default_export_filename("Alpine Lake", ExportFormat.JSON_RGB) == "Alpine Lake.json"
    assert default_export_filename("Alpine Lake", ExportFormat.PYTHON_RGB) == "Alpine Lake.py"
    assert default_export_filename("Alpine Lake", ExportFormat.CSS_VARS) == "Alpine Lake.css"
    assert default_export_filename("  ", ExportFormat.JSON_HEX) == "theme.json"
    assert default_export_filename("a/b:c*", ExportFormat.PYTHON_RGB) == "a_b_c_.py"
    assert default_export_filename("my_theme.json", ExportFormat.JSON_RGB) == "my_theme.json"


def test_export_all_16_roles_canonical_order_and_keys() -> None:
    colors_16 = [(i * 15, (i * 23) % 256, (255 - i * 13) % 256) for i in range(16)]
    reversed_roles = list(reversed(ROLE_ORDER))
    expected_keys = [
        "background",
        "text",
        "accent",
        "surface",
        "accent_2",
        "muted",
        "border",
        "highlight",
        "accent_3",
        "surface_2",
        "divider",
        "shadow",
        "accent_4",
        "surface_3",
        "muted_2",
        "border_2",
    ]
    expected_vars = [f"--color-{k.replace('_', '-')}" for k in expected_keys]

    assert [role_to_key(r) for r in ROLE_ORDER] == expected_keys
    assert [role_to_css_var(r) for r in ROLE_ORDER] == expected_vars

    json_rgb = json.loads(export_palette(colors_16, ExportFormat.JSON_RGB, roles=reversed_roles, theme_name="Full16"))
    assert list(json_rgb["Full16"].keys()) == expected_keys
    assert json_rgb["Full16"]["border_2"] == list(colors_16[0])

    json_hex = json.loads(export_palette(colors_16, ExportFormat.JSON_HEX, roles=reversed_roles, theme_name="Full16"))
    assert list(json_hex["Full16"].keys()) == expected_keys

    py_rgb = ast.literal_eval(
        export_palette(colors_16, ExportFormat.PYTHON_RGB, roles=reversed_roles, theme_name="Full16")
    )
    assert list(py_rgb["Full16"].keys()) == expected_keys
    assert py_rgb["Full16"]["background"] == colors_16[15]

    css_out = export_palette(colors_16, ExportFormat.CSS_VARS, roles=reversed_roles, theme_name="Full16")
    css_vars_found = re.findall(r"(--color-[a-z0-9-]+):", css_out)
    assert css_vars_found == expected_vars
