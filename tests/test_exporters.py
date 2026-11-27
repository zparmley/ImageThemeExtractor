"""Unit tests for clipboard palette exporters."""

import ast
import json
import re

from imagethemeextractor.core.exporters import ExportFormat, export_palette

SAMPLE = [(18, 52, 86), (255, 183, 3), (241, 250, 238)]


def test_export_json_rgb() -> None:
    out = export_palette(SAMPLE, ExportFormat.JSON_RGB)
    parsed = json.loads(out)
    assert parsed == [[18, 52, 86], [255, 183, 3], [241, 250, 238]]


def test_export_json_hex() -> None:
    out = export_palette(SAMPLE, ExportFormat.JSON_HEX)
    parsed = json.loads(out)
    assert len(parsed) == 3
    for item in parsed:
        assert re.fullmatch(r"#[0-9A-F]{6}", item)
    assert parsed == ["#123456", "#FFB703", "#F1FAEE"]


def test_export_python_rgb() -> None:
    out = export_palette(SAMPLE, ExportFormat.PYTHON_RGB)
    parsed = ast.literal_eval(out)
    assert parsed == SAMPLE


def test_export_css_vars() -> None:
    out = export_palette(SAMPLE, ExportFormat.CSS_VARS)
    assert out.startswith(":root {")
    assert "--color-1: #123456;" in out
    assert "--color-2: #FFB703;" in out
    assert "--color-3: #F1FAEE;" in out
