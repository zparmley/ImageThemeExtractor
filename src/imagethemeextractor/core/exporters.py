"""Palette export formatters for clipboard copying."""

from __future__ import annotations

import json
from enum import Enum
from typing import Sequence

from imagethemeextractor.core.color_space import rgb_to_hex
from imagethemeextractor.core.models import RGB


class ExportFormat(str, Enum):
    """Supported clipboard export formats."""

    JSON_RGB = "JSON (RGB)"
    JSON_HEX = "JSON (Hex)"
    PYTHON_RGB = "Python (RGB)"
    CSS_VARS = "CSS Variables"


def export_palette(colors: Sequence[RGB], fmt: ExportFormat) -> str:
    """Format an extracted color palette according to the chosen ExportFormat."""
    if fmt is ExportFormat.JSON_RGB:
        return json.dumps([[int(r), int(g), int(b)] for r, g, b in colors], indent=2)

    if fmt is ExportFormat.JSON_HEX:
        return json.dumps([rgb_to_hex(c) for c in colors], indent=2)

    if fmt is ExportFormat.PYTHON_RGB:
        if not colors:
            return "[]"
        lines = ["["]
        for r, g, b in colors:
            lines.append(f"    ({int(r)}, {int(g)}, {int(b)}),")
        lines.append("]")
        return "\n".join(lines)

    if fmt is ExportFormat.CSS_VARS:
        lines = [":root {"]
        for idx, c in enumerate(colors, start=1):
            lines.append(f"  --color-{idx}: {rgb_to_hex(c)};")
        lines.append("}")
        return "\n".join(lines)

    raise ValueError(f"Unsupported export format: {fmt}")
