"""Halloy IRC client theme export (a TOML file for Halloy's `themes` folder).

Built on the same derived palette as the Neovim scheme (`nvim.nvim_palette`), which comes from
the terminal mapping and so works for every driver. Text colors are ANSI colors (4.5:1 on the
background); surfaces are background tints that keep the foreground at 4.5:1.

- The sidebar (`general.background`, primary buttons) is the surface tint; the chat buffer is the
  background. Selected items use the selection color; the focus border and unread indicator use
  the accent (cursor) color.
- Nicknames are cyan, URLs blue, actions green italic, code bright cyan. Timestamps, offline
  nicknames, and server messages are dim (3:1); topics and secondary text are the dimmest color
  that keeps 4.5:1.
- Mentions are highlighted with the yellow-tinted search background.
- IRC formatting colors map onto the ANSI colors (orange and brown are red/yellow blends).
"""

from __future__ import annotations

from typing import Sequence

from imagethemeextractor.core.color_space import wcag_contrast_ratio
from imagethemeextractor.core.ghostty import _blend_until, _hex, _mix
from imagethemeextractor.core.models import RGB
from imagethemeextractor.core.nvim import TEXT_CONTRAST, _soft_bg, colorscheme_name, nvim_palette

SECONDARY_CONTRAST = 4.6  # a little over 4.5 so rounding never drops it below


def halloy_sections(colors: Sequence[RGB], roles: Sequence[str] | None = None) -> dict[str, dict[str, object]]:
    """Section name -> {key: RGB, or (RGB, font_style)} for a Halloy theme."""
    c = nvim_palette(colors, roles)
    bg, fg = c["bg"], c["fg"]
    secondary = _blend_until(bg, fg, bg, SECONDARY_CONTRAST)
    hover = _soft_bg(c["surface_high"], fg, 0.06, fg)
    selected_hover = _soft_bg(c["selection"], fg, 0.06, fg)
    # IRC orange and brown have no ANSI slot: blend red toward yellow, keeping 4.5:1.
    orange = _mix(c["red"], c["yellow"], 0.5)
    if wcag_contrast_ratio(orange, bg) < TEXT_CONTRAST:
        orange = c["yellow"]
    brown = _mix(c["red"], c["yellow"], 0.3)
    if wcag_contrast_ratio(brown, bg) < TEXT_CONTRAST:
        brown = c["red"]

    return {
        "general": {
            "background": c["surface"],
            "border": c["border"],
            "horizontal_rule": c["surface_high"],
            "horizontal_rule_text": c["comment"],
            "scrollbar": c["surface_high"],
            "unread_indicator": c["accent"],
            "highlight_indicator": c["yellow"],
        },
        "text": {
            "primary": fg,
            "secondary": secondary,
            "tertiary": c["magenta"],
            "success": c["green"],
            "error": c["red"],
            "warning": c["yellow"],
            "info": c["cyan"],
            "debug": c["blue"],
            "trace": c["comment"],
        },
        "buffer": {
            "action": (c["green"], "italic"),
            "background": bg,
            "background_text_input": c["surface"],
            "background_title_bar": c["surface"],
            "border": c["border"],
            "border_selected": c["line_nr"],
            "code": c["bright_cyan"],
            "focus_border": c["accent"],
            "focus_background": c["surface"],
            "highlight": c["search"],
            "nickname": c["cyan"],
            "nickname_offline": c["comment"],
            "self_message": fg,
            "selection": c["selection"],
            "timestamp": c["comment"],
            "topic": secondary,
            "url": c["blue"],
            "backlog_rule": c["border"],
            "backlog_rule_text": c["comment"],
            "date_rule": c["border"],
            "date_rule_text": c["comment"],
        },
        "buffer.server_messages": {
            "default": c["comment"],
            "fail": c["red"],
            "warn": c["yellow"],
        },
        "buttons.primary": {
            "background": c["surface"],
            "background_hover": c["surface_high"],
            "background_selected": c["selection"],
            "background_selected_hover": selected_hover,
            "border_active": c["accent"],
        },
        "buttons.secondary": {
            "background": c["surface_high"],
            "background_hover": hover,
            "background_selected": c["selection"],
            "background_selected_hover": selected_hover,
            "border_active": c["accent"],
        },
        "formatting": {
            "white": c["bright_white"],
            "black": c["black"],
            "blue": c["blue"],
            "green": c["green"],
            "red": c["red"],
            "brown": brown,
            "magenta": c["magenta"],
            "orange": orange,
            "yellow": c["yellow"],
            "lightgreen": c["bright_green"],
            "cyan": c["cyan"],
            "lightcyan": c["bright_cyan"],
            "lightblue": c["bright_blue"],
            "pink": c["bright_magenta"],
            "grey": c["bright_black"],
            "lightgrey": c["white"],
        },
    }


def _toml_value(value: object) -> str:
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], str):
        return f'{{ color = "{_hex(value[0])}", font_style = "{value[1]}" }}'  # type: ignore[arg-type]
    return f'"{_hex(value)}"'  # type: ignore[arg-type]


def format_halloy(colors: Sequence[RGB], roles: Sequence[str] | None = None, theme_name: str | None = None) -> str:
    """Render a Halloy theme TOML file."""
    sections = halloy_sections(colors, roles)
    name = colorscheme_name(theme_name)
    title = " ".join((theme_name or "").split()) or name
    lines = [
        f"# {title}",
        "# Generated by ImageThemeExtractor.",
        f'# Save as themes/{name}.toml in Halloy\'s config folder, then set theme = "{name}" in config.toml',
    ]
    for section, values in sections.items():
        width = max(len(k) for k in values)
        lines += ["", f"[{section}]"]
        lines += [f"{key:<{width}} = {_toml_value(value)}" for key, value in values.items()]
    return "\n".join(lines)
