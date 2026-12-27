"""Neovim colorscheme export (a Lua file for `~/.config/nvim/colors/`).

The scheme is built on the terminal mapping (`ghostty.ghostty_colors`), so it works for every
driver: UI-role palettes are mapped onto terminal colors first, and Terminal-driver palettes are
used as they are. Syntax uses the ANSI colors, which are already 4.5:1 on the background:

- Keyword / Statement: magenta. Function: blue. String: green. Type: yellow.
  Constant / Number / Boolean: cyan. PreProc / Include: bright magenta. Special: bright cyan.
- Comments are the foreground faded toward the background until 3:1 (dim but readable).
- Diagnostics: error red, warning yellow, info blue, hint cyan, ok green.

Editor surfaces (floats, status line, cursor line, diff and search backgrounds) are the
background tinted a little toward the foreground or an ANSI color, backed off until the
foreground keeps 4.5:1 on them.
"""

from __future__ import annotations

import re
from typing import Sequence

from imagethemeextractor.core.color_space import wcag_contrast_ratio
from imagethemeextractor.core.ghostty import _blend_until, _hex, _mix, ghostty_colors
from imagethemeextractor.core.models import RGB

TEXT_CONTRAST = 4.5
COMMENT_CONTRAST = 3.0
LINE_NR_CONTRAST = 2.2
BORDER_CONTRAST = 1.6
NONTEXT_CONTRAST = 1.45

ANSI_KEYS = (
    "black", "red", "green", "yellow", "blue", "magenta", "cyan", "white",
    "bright_black", "bright_red", "bright_green", "bright_yellow",
    "bright_blue", "bright_magenta", "bright_cyan", "bright_white",
)  # fmt: skip

# Highlight groups: name -> attributes. String values name a palette key; "link" names a group.
GROUPS: tuple[tuple[str, dict[str, object]], ...] = (
    # Editor
    ("Normal", {"fg": "fg", "bg": "bg"}),
    ("NormalFloat", {"fg": "fg", "bg": "surface"}),
    ("FloatBorder", {"fg": "border", "bg": "surface"}),
    ("FloatTitle", {"fg": "accent", "bg": "surface", "bold": True}),
    ("Cursor", {"fg": "cursor_text", "bg": "accent"}),
    ("lCursor", {"link": "Cursor"}),
    ("CursorIM", {"link": "Cursor"}),
    ("TermCursor", {"link": "Cursor"}),
    ("CursorLine", {"bg": "cursorline"}),
    ("CursorColumn", {"bg": "cursorline"}),
    ("ColorColumn", {"bg": "cursorline"}),
    ("LineNr", {"fg": "line_nr"}),
    ("LineNrAbove", {"link": "LineNr"}),
    ("LineNrBelow", {"link": "LineNr"}),
    ("CursorLineNr", {"fg": "accent", "bold": True}),
    ("SignColumn", {"fg": "line_nr"}),
    ("FoldColumn", {"fg": "line_nr"}),
    ("Folded", {"fg": "comment", "bg": "surface"}),
    ("NonText", {"fg": "nontext"}),
    ("Whitespace", {"fg": "nontext"}),
    ("SpecialKey", {"fg": "nontext"}),
    ("EndOfBuffer", {"fg": "nontext"}),
    ("Conceal", {"fg": "comment"}),
    ("WinSeparator", {"fg": "border"}),
    ("VertSplit", {"link": "WinSeparator"}),
    ("StatusLine", {"fg": "fg", "bg": "surface_high"}),
    ("StatusLineNC", {"fg": "comment", "bg": "surface"}),
    ("WinBar", {"fg": "fg", "bold": True}),
    ("WinBarNC", {"fg": "comment"}),
    ("TabLine", {"fg": "comment", "bg": "surface"}),
    ("TabLineFill", {"bg": "surface"}),
    ("TabLineSel", {"fg": "cursor_text", "bg": "accent", "bold": True}),
    ("Visual", {"bg": "selection"}),
    ("VisualNOS", {"link": "Visual"}),
    ("Search", {"fg": "fg", "bg": "search"}),
    ("IncSearch", {"fg": "cursor_text", "bg": "accent"}),
    ("CurSearch", {"link": "IncSearch"}),
    ("Substitute", {"fg": "bg", "bg": "red"}),
    ("MatchParen", {"bg": "match", "bold": True}),
    ("Pmenu", {"fg": "fg", "bg": "surface"}),
    ("PmenuSel", {"fg": "fg", "bg": "selection", "bold": True}),
    ("PmenuKind", {"fg": "blue", "bg": "surface"}),
    ("PmenuExtra", {"fg": "comment", "bg": "surface"}),
    ("PmenuSbar", {"bg": "surface_high"}),
    ("PmenuThumb", {"bg": "line_nr"}),
    ("WildMenu", {"link": "PmenuSel"}),
    ("Directory", {"fg": "blue"}),
    ("Title", {"fg": "blue", "bold": True}),
    ("Question", {"fg": "green"}),
    ("MoreMsg", {"fg": "green"}),
    ("ModeMsg", {"fg": "fg", "bold": True}),
    ("ErrorMsg", {"fg": "red"}),
    ("WarningMsg", {"fg": "yellow"}),
    ("QuickFixLine", {"bg": "selection", "bold": True}),
    ("SpellBad", {"sp": "red", "undercurl": True}),
    ("SpellCap", {"sp": "yellow", "undercurl": True}),
    ("SpellLocal", {"sp": "cyan", "undercurl": True}),
    ("SpellRare", {"sp": "magenta", "undercurl": True}),
    # Syntax
    ("Comment", {"fg": "comment", "italic": True}),
    ("Constant", {"fg": "cyan"}),
    ("String", {"fg": "green"}),
    ("Character", {"fg": "green"}),
    ("Number", {"fg": "cyan"}),
    ("Boolean", {"fg": "cyan"}),
    ("Float", {"fg": "cyan"}),
    ("Identifier", {"fg": "fg"}),
    ("Function", {"fg": "blue"}),
    ("Statement", {"fg": "magenta"}),
    ("Keyword", {"fg": "magenta"}),
    ("Conditional", {"fg": "magenta"}),
    ("Repeat", {"fg": "magenta"}),
    ("Label", {"fg": "magenta"}),
    ("Exception", {"fg": "magenta"}),
    ("Operator", {"fg": "muted"}),
    ("PreProc", {"fg": "bright_magenta"}),
    ("Include", {"fg": "bright_magenta"}),
    ("Define", {"fg": "bright_magenta"}),
    ("Macro", {"fg": "bright_magenta"}),
    ("Type", {"fg": "yellow"}),
    ("StorageClass", {"fg": "yellow"}),
    ("Structure", {"fg": "yellow"}),
    ("Typedef", {"fg": "yellow"}),
    ("Special", {"fg": "bright_cyan"}),
    ("SpecialChar", {"fg": "bright_cyan"}),
    ("Tag", {"fg": "magenta"}),
    ("Delimiter", {"fg": "muted"}),
    ("SpecialComment", {"fg": "comment", "bold": True}),
    ("Debug", {"fg": "red"}),
    ("Underlined", {"fg": "blue", "underline": True}),
    ("Error", {"fg": "red"}),
    ("Todo", {"fg": "bg", "bg": "yellow", "bold": True}),
    # Tree-sitter groups Neovim gives their own colors (the rest link to the groups above)
    ("@variable", {"fg": "fg"}),
    ("@variable.builtin", {"fg": "bright_cyan"}),
    ("@variable.parameter", {"fg": "fg", "italic": True}),
    ("@variable.member", {"fg": "fg"}),
    ("@property", {"fg": "fg"}),
    ("@module", {"fg": "yellow"}),
    ("@constructor", {"fg": "yellow"}),
    ("@punctuation", {"fg": "muted"}),
    ("@tag", {"fg": "magenta"}),
    ("@tag.attribute", {"fg": "yellow"}),
    ("@tag.delimiter", {"fg": "muted"}),
    ("@markup.heading", {"fg": "blue", "bold": True}),
    ("@markup.link", {"fg": "blue"}),
    ("@markup.link.url", {"fg": "blue", "underline": True}),
    ("@markup.raw", {"fg": "green"}),
    ("@markup.italic", {"italic": True}),
    ("@markup.strong", {"bold": True}),
    ("@markup.strikethrough", {"strikethrough": True}),
    # Diagnostics
    ("DiagnosticError", {"fg": "red"}),
    ("DiagnosticWarn", {"fg": "yellow"}),
    ("DiagnosticInfo", {"fg": "blue"}),
    ("DiagnosticHint", {"fg": "cyan"}),
    ("DiagnosticOk", {"fg": "green"}),
    ("DiagnosticUnderlineError", {"sp": "red", "undercurl": True}),
    ("DiagnosticUnderlineWarn", {"sp": "yellow", "undercurl": True}),
    ("DiagnosticUnderlineInfo", {"sp": "blue", "undercurl": True}),
    ("DiagnosticUnderlineHint", {"sp": "cyan", "undercurl": True}),
    ("DiagnosticUnderlineOk", {"sp": "green", "undercurl": True}),
    ("DiagnosticVirtualTextError", {"fg": "red", "bg": "error_bg"}),
    ("DiagnosticVirtualTextWarn", {"fg": "yellow", "bg": "warn_bg"}),
    ("DiagnosticVirtualTextInfo", {"fg": "blue", "bg": "info_bg"}),
    ("DiagnosticVirtualTextHint", {"fg": "cyan", "bg": "hint_bg"}),
    ("DiagnosticVirtualTextOk", {"fg": "green", "bg": "ok_bg"}),
    # Diff and version control
    ("DiffAdd", {"bg": "diff_add"}),
    ("DiffDelete", {"bg": "diff_delete"}),
    ("DiffChange", {"bg": "diff_change"}),
    ("DiffText", {"bg": "diff_text", "bold": True}),
    ("Added", {"fg": "green"}),
    ("Changed", {"fg": "blue"}),
    ("Removed", {"fg": "red"}),
    ("diffAdded", {"link": "Added"}),
    ("diffChanged", {"link": "Changed"}),
    ("diffRemoved", {"link": "Removed"}),
    ("GitSignsAdd", {"link": "Added"}),
    ("GitSignsChange", {"link": "Changed"}),
    ("GitSignsDelete", {"link": "Removed"}),
    # LSP
    ("LspReferenceText", {"bg": "cursorline"}),
    ("LspReferenceRead", {"bg": "cursorline"}),
    ("LspReferenceWrite", {"bg": "cursorline", "underline": True}),
    ("LspInlayHint", {"fg": "comment", "italic": True}),
    ("LspSignatureActiveParameter", {"fg": "accent", "bold": True}),
)


def _soft_bg(bg: RGB, tint: RGB, t: float, fg: RGB) -> RGB:
    """`bg` blended toward `tint` by `t`, backed off until `fg` keeps 4.5:1 on it."""
    out = _mix(bg, tint, t)
    while wcag_contrast_ratio(fg, out) < TEXT_CONTRAST and t > 0.0:
        t = max(0.0, t - 0.02)
        out = _mix(bg, tint, t)
    return out


def colorscheme_name(theme_name: str | None) -> str:
    """A `:colorscheme` name (and file stem): lowercase words joined by hyphens."""
    slug = re.sub(r"[^a-z0-9]+", "-", (theme_name or "").lower()).strip("-")
    return slug or "imagetheme"


def is_light(bg: RGB, fg: RGB) -> bool:
    return _luminance_rank(bg) > _luminance_rank(fg)


def _luminance_rank(rgb: RGB) -> float:
    return wcag_contrast_ratio(rgb, (0, 0, 0))


def nvim_palette(colors: Sequence[RGB], roles: Sequence[str] | None = None) -> dict[str, RGB]:
    """Named colors the scheme uses: the 16 ANSI colors plus derived editor shades."""
    term = ghostty_colors(colors, roles)
    bg: RGB = term["background"]  # type: ignore[assignment]
    fg: RGB = term["foreground"]  # type: ignore[assignment]
    ansi: list[RGB] = term["palette"]  # type: ignore[assignment]
    pal: dict[str, RGB] = {"bg": bg, "fg": fg}
    pal.update(zip(ANSI_KEYS, ansi))
    pal["accent"] = term["cursor-color"]  # type: ignore[assignment]
    pal["cursor_text"] = term["cursor-text"]  # type: ignore[assignment]
    pal["selection"] = term["selection-background"]  # type: ignore[assignment]
    if wcag_contrast_ratio(fg, pal["selection"]) < TEXT_CONTRAST:  # a locked or tinted selection
        pal["selection"] = _soft_bg(bg, pal["selection"], 1.0, fg)

    pal["surface"] = _soft_bg(bg, fg, 0.06, fg)
    pal["surface_high"] = _soft_bg(bg, fg, 0.12, fg)
    pal["cursorline"] = _soft_bg(bg, fg, 0.05, fg)
    pal["comment"] = _blend_until(bg, fg, bg, COMMENT_CONTRAST)
    pal["line_nr"] = _blend_until(bg, fg, bg, LINE_NR_CONTRAST)
    pal["border"] = _blend_until(bg, fg, bg, BORDER_CONTRAST)
    pal["nontext"] = _blend_until(bg, fg, bg, NONTEXT_CONTRAST)
    muted = _mix(fg, bg, 0.25)
    pal["muted"] = muted if wcag_contrast_ratio(muted, bg) >= TEXT_CONTRAST else fg
    pal["search"] = _soft_bg(bg, pal["yellow"], 0.35, fg)
    pal["match"] = _soft_bg(bg, pal["accent"], 0.30, fg)
    pal["diff_add"] = _soft_bg(bg, pal["green"], 0.18, fg)
    pal["diff_delete"] = _soft_bg(bg, pal["red"], 0.18, fg)
    pal["diff_change"] = _soft_bg(bg, pal["blue"], 0.14, fg)
    pal["diff_text"] = _soft_bg(bg, pal["blue"], 0.30, fg)
    for key, hue in (("error_bg", "red"), ("warn_bg", "yellow"), ("info_bg", "blue"), ("hint_bg", "cyan"), ("ok_bg", "green")):
        pal[key] = _soft_bg(bg, pal[hue], 0.10, pal[hue])
    return pal


def _lua_attrs(attrs: dict[str, object]) -> str:
    parts = []
    for key, value in attrs.items():
        if key == "link":
            parts.append(f'link = "{value}"')
        elif value is True:
            parts.append(f"{key} = true")
        else:
            parts.append(f"{key} = c.{value}")
    return "{ " + ", ".join(parts) + " }"


def format_nvim(colors: Sequence[RGB], roles: Sequence[str] | None = None, theme_name: str | None = None) -> str:
    """Render a Neovim Lua colorscheme."""
    pal = nvim_palette(colors, roles)
    name = colorscheme_name(theme_name)
    title = " ".join((theme_name or "").split()) or name
    background = "light" if is_light(pal["bg"], pal["fg"]) else "dark"
    width = max(len(k) for k in pal)
    lines = [
        f"-- {title}",
        "-- Generated by ImageThemeExtractor.",
        f"-- Save as ~/.config/nvim/colors/{name}.lua, then run :colorscheme {name}",
        "",
        'vim.cmd("highlight clear")',
        'if vim.fn.exists("syntax_on") == 1 then',
        '  vim.cmd("syntax reset")',
        "end",
        f'vim.o.background = "{background}"',
        f'vim.g.colors_name = "{name}"',
        "",
        "local c = {",
        *(f'  {key:<{width}} = "{_hex(rgb)}",' for key, rgb in pal.items()),
        "}",
        "",
        "local groups = {",
    ]
    for group, attrs in GROUPS:
        key = group if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", group) else f'["{group}"]'
        lines.append(f"  {key} = {_lua_attrs(attrs)},")
    lines += [
        "}",
        "",
        "for group, spec in pairs(groups) do",
        "  vim.api.nvim_set_hl(0, group, spec)",
        "end",
        "",
        "for i, key in ipairs({",
        "  " + ", ".join(f'"{k}"' for k in ANSI_KEYS[:8]) + ",",
        "  " + ", ".join(f'"{k}"' for k in ANSI_KEYS[8:]) + ",",
        "}) do",
        '  vim.g["terminal_color_" .. (i - 1)] = c[key]',
        "end",
    ]
    return "\n".join(lines)
