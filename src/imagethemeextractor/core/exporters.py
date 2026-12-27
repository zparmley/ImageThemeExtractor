"""Palette export formatters for clipboard copying."""

from __future__ import annotations

import json
import re
from enum import Enum
from typing import Sequence

from imagethemeextractor.core.color_space import rgb_to_hex
from imagethemeextractor.core.ghostty import format_ghostty
from imagethemeextractor.core.halloy import format_halloy
from imagethemeextractor.core.kitty import format_kitty
from imagethemeextractor.core.nvim import colorscheme_name, format_nvim
from imagethemeextractor.core.models import RGB
from imagethemeextractor.core.theme_roles import ROLE_ORDER


class ExportFormat(str, Enum):
    """Supported export formats."""

    JSON_RGB = "JSON (RGB)"
    JSON_HEX = "JSON (Hex)"
    PYTHON_RGB = "Python (RGB)"
    CSS_VARS = "CSS Variables"
    GHOSTTY = "Ghostty Theme"
    KITTY = "Kitty Theme"
    NVIM = "Neovim Colorscheme"
    HALLOY = "Halloy Theme"


def export_extension(fmt: ExportFormat) -> str:
    """Return the default file extension (with leading dot) for an ExportFormat."""
    if fmt in (ExportFormat.JSON_RGB, ExportFormat.JSON_HEX):
        return ".json"
    if fmt is ExportFormat.PYTHON_RGB:
        return ".py"
    if fmt is ExportFormat.CSS_VARS:
        return ".css"
    if fmt is ExportFormat.GHOSTTY:
        return ""  # Ghostty finds themes by bare file name in ~/.config/ghostty/themes/
    if fmt is ExportFormat.KITTY:
        return ".conf"
    if fmt is ExportFormat.NVIM:
        return ".lua"
    if fmt is ExportFormat.HALLOY:
        return ".toml"
    raise ValueError(f"Unsupported export format: {fmt}")


def export_file_filter(fmt: ExportFormat) -> str:
    """Return the QFileDialog file filter string for an ExportFormat."""
    if fmt in (ExportFormat.JSON_RGB, ExportFormat.JSON_HEX):
        return "JSON Files (*.json);;All Files (*)"
    if fmt is ExportFormat.PYTHON_RGB:
        return "Python Files (*.py);;All Files (*)"
    if fmt is ExportFormat.CSS_VARS:
        return "CSS Files (*.css);;All Files (*)"
    if fmt is ExportFormat.GHOSTTY:
        return "Ghostty Themes (*);;All Files (*)"
    if fmt is ExportFormat.KITTY:
        return "Kitty Themes (*.conf);;All Files (*)"
    if fmt is ExportFormat.NVIM:
        return "Neovim Colorschemes (*.lua);;All Files (*)"
    if fmt is ExportFormat.HALLOY:
        return "Halloy Themes (*.toml);;All Files (*)"
    raise ValueError(f"Unsupported export format: {fmt}")


def default_export_filename(theme_name: str | None, fmt: ExportFormat) -> str:
    """Build a sanitized default filename `<theme_name><ext>` for saving."""
    ext = export_extension(fmt)
    if fmt in (ExportFormat.NVIM, ExportFormat.HALLOY):
        # The app loads the theme by file name (:colorscheme <name>, theme = "<name>").
        return f"{colorscheme_name(theme_name)}{ext}"
    raw = (theme_name or "").strip() or "theme"
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", raw).strip(" .")
    base = cleaned or "theme"
    if not ext or base.lower().endswith(ext):
        return base
    return f"{base}{ext}"


def role_to_key(role: str) -> str:
    """Normalize a semantic role name into a snake_case dictionary key."""
    return re.sub(r"[^a-z0-9]+", "_", role.strip().lower()).strip("_")


def role_to_css_var(role: str) -> str:
    """Normalize a semantic role name into a CSS custom property name."""
    slug = re.sub(r"[^a-z0-9]+", "-", role.strip().lower()).strip("-")
    return f"--color-{slug}" if slug else ""


def _unique_name(base: str, used: set[str], sep: str) -> str:
    candidate = base
    suffix = 2
    while candidate in used:
        candidate = f"{base}{sep}{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def _build_export_entries(
    colors: Sequence[RGB],
    roles: Sequence[str] | None,
) -> list[tuple[str, str, RGB]]:
    if roles is not None and len(roles) != len(colors):
        raise ValueError(f"roles length ({len(roles)}) must match colors length ({len(colors)})")

    if roles is None:
        return [
            (f"color_{idx + 1}", f"--color-{idx + 1}", rgb)
            for idx, rgb in enumerate(colors)
        ]

    rank = {name: i for i, name in enumerate(ROLE_ORDER)}
    ordered = sorted(
        [(idx, roles[idx], colors[idx]) for idx in range(len(colors))],
        key=lambda item: (rank.get(item[1], len(ROLE_ORDER)), item[0]),
    )

    used_keys: set[str] = set()
    used_vars: set[str] = set()
    entries: list[tuple[str, str, RGB]] = []
    for idx, role, rgb in ordered:
        base_key = role_to_key(role) or f"color_{idx + 1}"
        base_var = role_to_css_var(role) or f"--color-{idx + 1}"
        key = _unique_name(base_key, used_keys, "_")
        css_var = _unique_name(base_var, used_vars, "-")
        entries.append((key, css_var, rgb))
    return entries


def export_palette(
    colors: Sequence[RGB],
    fmt: ExportFormat,
    roles: Sequence[str] | None = None,
    theme_name: str | None = None,
) -> str:
    """Format an extracted color palette keyed by theme name and semantic role names."""
    if fmt is ExportFormat.GHOSTTY:
        return format_ghostty(colors, roles, theme_name)
    if fmt is ExportFormat.KITTY:
        return format_kitty(colors, roles, theme_name)
    if fmt is ExportFormat.NVIM:
        return format_nvim(colors, roles, theme_name)
    if fmt is ExportFormat.HALLOY:
        return format_halloy(colors, roles, theme_name)

    entries = _build_export_entries(colors, roles)
    resolved_name = (theme_name or "").strip() or "theme"

    if fmt is ExportFormat.JSON_RGB:
        inner = {key: [int(r), int(g), int(b)] for key, _, (r, g, b) in entries}
        return json.dumps({resolved_name: inner}, indent=2)

    if fmt is ExportFormat.JSON_HEX:
        inner = {key: rgb_to_hex(rgb) for key, _, rgb in entries}
        return json.dumps({resolved_name: inner}, indent=2)

    if fmt is ExportFormat.PYTHON_RGB:
        if not entries:
            return f"{{{json.dumps(resolved_name)}: {{}}}}"
        lines = ["{", f"    {json.dumps(resolved_name)}: {{"]
        for key, _, (r, g, b) in entries:
            lines.append(f"        {json.dumps(key)}: ({int(r)}, {int(g)}, {int(b)}),")
        lines.append("    },")
        lines.append("}")
        return "\n".join(lines)

    if fmt is ExportFormat.CSS_VARS:
        safe_comment = resolved_name.replace("*/", "* /")
        lines = [f"/* {safe_comment} */", ":root {"]
        for _, css_var, rgb in entries:
            lines.append(f"  {css_var}: {rgb_to_hex(rgb)};")
        lines.append("}")
        return "\n".join(lines)

    raise ValueError(f"Unsupported export format: {fmt}")
