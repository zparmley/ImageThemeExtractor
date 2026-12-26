"""Map a semantic palette onto a Ghostty terminal theme (16 ANSI colors plus UI colors).

Choices, in order of preference:
- background / foreground come from the Background and Text roles.
- ANSI 0/8 ("black") and 7/15 ("white") are the darker and lighter of those two,
  nudged toward each other in OKLab, so they stay in the theme's own tint.
- ANSI 1-6 (red, green, yellow, blue, magenta, cyan) reuse a palette color whose hue
  is near the slot's hue; otherwise one is made at that hue with the palette's typical
  chroma. Each is darkened or lightened until it reads as text on the background.
  Bright variants 9-14 sit further from the background and slightly more saturated.
- cursor-color is the Accent (made legible), selection-background is the Surface when
  text stays readable on it, otherwise a blend of background and foreground.
"""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from imagethemeextractor.core.color_space import (
    oklab_to_oklch,
    oklab_to_srgb,
    oklch_to_srgb_gamut_mapped,
    srgb_to_oklab,
    wcag_contrast_ratio,
)
from imagethemeextractor.core.models import RGB
from imagethemeextractor.core.theme_roles import ANSI_NAMES, assign_theme_roles, is_terminal_roles

# ANSI slot -> target OKLCH hue in degrees (red, green, yellow, blue, magenta, cyan)
ANSI_HUES: dict[int, float] = {1: 25.0, 2: 145.0, 3: 95.0, 4: 260.0, 5: 330.0, 6: 200.0}
HUE_MATCH_DEGREES = 30.0  # a palette color within this of a slot's hue is reused for it
MIN_CHROMA_FOR_MATCH = 0.04  # greys never stand in for a hue
TEXT_CONTRAST = 4.5  # WCAG AA for ANSI colors used as text
CURSOR_CONTRAST = 3.0
SELECTION_TEXT_CONTRAST = 4.5
SELECTION_MIN_CONTRAST = 1.25  # selection must visibly differ from the background
BRIGHT_BLACK_CONTRAST = 3.0  # ANSI 8 carries comments and shell autosuggestions
BRIGHT_LIGHTNESS_SHIFT = 0.08
BRIGHT_CHROMA_SCALE = 1.1


def _lch(rgb: RGB) -> tuple[float, float, float]:
    L, C, H = oklab_to_oklch(srgb_to_oklab(np.array(rgb, dtype=np.uint8)))
    return float(L), float(C), float(H)


def _mix(a: RGB, b: RGB, t: float) -> RGB:
    """Interpolate from `a` toward `b` by `t` in OKLab."""
    lab = (1.0 - t) * srgb_to_oklab(np.array(a, dtype=np.uint8)) + t * srgb_to_oklab(np.array(b, dtype=np.uint8))
    out = oklab_to_srgb(lab).astype(int).tolist()
    return (int(out[0]), int(out[1]), int(out[2]))


def _blend_until(start: RGB, toward: RGB, against: RGB, min_ratio: float, t0: float = 0.0) -> RGB:
    """Blend `start` toward `toward` (from `t0`, in small steps) until it reaches `min_ratio` against `against`."""
    t = t0
    out = _mix(start, toward, t) if t > 0 else start
    while wcag_contrast_ratio(out, against) < min_ratio and t < 1.0:
        t = min(1.0, t + 0.02)
        out = _mix(start, toward, t)
    return out


def bright_black(bg: RGB, dark_end: RGB, light_end: RGB) -> RGB:
    """ANSI 8: the dark end lifted a quarter of the way, and further until readable as dim text."""
    if dark_end == bg:  # dark theme: lift toward the light end until it reads on the background
        return _blend_until(dark_end, light_end, bg, BRIGHT_BLACK_CONTRAST, t0=0.24)
    return _mix(dark_end, light_end, 0.24)  # light theme: already a dark tone on a light background


def _hue_distance_deg(h1_rad: float, h2_deg: float) -> float:
    d = abs(math.degrees(h1_rad) % 360.0 - h2_deg) % 360.0
    return min(d, 360.0 - d)


def _legible(L: float, C: float, H: float, bg: RGB, min_ratio: float, away: float) -> tuple[RGB, float]:
    """Move lightness away from the background until the color meets `min_ratio` against it."""
    rgb = oklch_to_srgb_gamut_mapped(L, C, H)
    while wcag_contrast_ratio(rgb, bg) < min_ratio and 0.0 < L < 1.0:
        L = min(1.0, max(0.0, L + 0.01 * away))
        rgb = oklch_to_srgb_gamut_mapped(L, C, H)
    return rgb, L


def _role_colors(colors: Sequence[RGB], roles: Sequence[str] | None) -> dict[str, RGB]:
    if roles is None or len(roles) != len(colors):
        roles = assign_theme_roles(colors).role_by_index
    by_role: dict[str, RGB] = {}
    for rgb, role in zip(colors, roles):
        by_role.setdefault(role, tuple(int(v) for v in rgb))  # type: ignore[arg-type]
    return by_role


def _match_ansi_hues(colors: Sequence[RGB]) -> dict[int, RGB]:
    """Assign distinct palette colors to ANSI hue slots, closest hue pairs first."""
    pairs = []
    for idx, rgb in enumerate(colors):
        _, C, H = _lch(rgb)
        if C < MIN_CHROMA_FOR_MATCH:
            continue
        for slot, target in ANSI_HUES.items():
            dist = _hue_distance_deg(H, target)
            if dist <= HUE_MATCH_DEGREES:
                pairs.append((dist - 40.0 * C, slot, idx))
    matched: dict[int, RGB] = {}
    used: set[int] = set()
    for _, slot, idx in sorted(pairs):
        if slot not in matched and idx not in used:
            matched[slot] = colors[idx]
            used.add(idx)
    return matched


def terminal_mapping_from_slots(colors: Sequence[RGB], roles: Sequence[str]) -> dict[str, object]:
    """The terminal mapping for colors that are already terminal slots (terminal driver)."""
    by_name = {role: tuple(int(v) for v in rgb) for role, rgb in zip(roles, colors)}
    return {
        "palette": [by_name[name] for name in ANSI_NAMES] + [by_name[f"Bright {name}"] for name in ANSI_NAMES],
        "background": by_name["Background"],
        "foreground": by_name["Foreground"],
        "cursor-color": by_name["Cursor"],
        "cursor-text": by_name["Cursor Text"],
        "selection-background": by_name["Selection Background"],
        "selection-foreground": by_name["Selection Foreground"],
    }


def ghostty_colors(colors: Sequence[RGB], roles: Sequence[str] | None = None) -> dict[str, object]:
    """Return {"palette": [16 RGB], "background": RGB, ...} for a 2..16 color palette.

    Colors labelled with terminal slots (from the terminal driver) are used as they are.
    """
    if is_terminal_roles(roles):
        return terminal_mapping_from_slots(colors, roles)  # type: ignore[arg-type]
    if len(colors) < 2:
        raise ValueError(f"Ghostty export needs at least 2 colors, got {len(colors)}")
    by_role = _role_colors(colors, roles)
    bg = by_role["Background"]
    fg = by_role["Text"]
    is_dark = _lch(bg)[0] < _lch(fg)[0]
    away = 1.0 if is_dark else -1.0  # lightness direction that increases contrast with bg
    dark_end, light_end = (bg, fg) if is_dark else (fg, bg)

    palette: list[RGB | None] = [None] * 16
    palette[0] = _mix(dark_end, light_end, 0.12)
    palette[8] = bright_black(bg, dark_end, light_end)
    palette[7] = _mix(light_end, dark_end, 0.14)
    palette[15] = _mix(light_end, dark_end, 0.04)

    chromas = [c for c in (_lch(rgb)[1] for rgb in colors) if c >= MIN_CHROMA_FOR_MATCH]
    typical_chroma = min(0.17, max(0.09, float(np.median(chromas)))) if chromas else 0.12
    base_l = 0.72 if is_dark else 0.52
    # Background and Text already supply 0/7/8/15 and fg; keep them out of the hue slots.
    matched = _match_ansi_hues([rgb for rgb in colors if tuple(rgb) not in (bg, fg)])
    for slot, target in ANSI_HUES.items():
        if slot in matched:
            L, C, H = _lch(matched[slot])
        else:
            L, C, H = base_l, typical_chroma, math.radians(target)
        normal, L = _legible(L, C, H, bg, TEXT_CONTRAST, away)
        bright_l = min(1.0, max(0.0, L + BRIGHT_LIGHTNESS_SHIFT * away))
        palette[slot] = normal
        palette[slot + 8] = oklch_to_srgb_gamut_mapped(bright_l, C * BRIGHT_CHROMA_SCALE, H)

    accent = by_role.get("Accent")
    if accent is not None:
        L, C, H = _lch(accent)
        cursor, _ = _legible(L, C, H, bg, CURSOR_CONTRAST, away)
    else:
        cursor = fg
    cursor_text = bg if wcag_contrast_ratio(cursor, bg) >= wcag_contrast_ratio(cursor, fg) else fg

    surface = by_role.get("Surface")
    if (
        surface is not None
        and wcag_contrast_ratio(surface, bg) >= SELECTION_MIN_CONTRAST
        and wcag_contrast_ratio(fg, surface) >= SELECTION_TEXT_CONTRAST
    ):
        selection = surface
    else:
        selection = _mix(bg, fg, 0.22)

    return {
        "palette": palette,
        "background": bg,
        "foreground": fg,
        "cursor-color": cursor,
        "cursor-text": cursor_text,
        "selection-background": selection,
        "selection-foreground": fg,
    }


def _hex(rgb: RGB) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def format_ghostty(colors: Sequence[RGB], roles: Sequence[str] | None = None, theme_name: str | None = None) -> str:
    """Render a Ghostty theme file (`key = value` lines)."""
    mapped = ghostty_colors(colors, roles)
    lines = []
    name = " ".join((theme_name or "").split())
    if name:
        lines.append(f"# {name}")
    lines += [f"palette = {i}={_hex(rgb)}" for i, rgb in enumerate(mapped["palette"])]  # type: ignore[arg-type]
    for key in ("background", "foreground", "cursor-color", "cursor-text", "selection-background", "selection-foreground"):
        lines.append(f"{key} = {_hex(mapped[key])}")  # type: ignore[arg-type]
    return "\n".join(lines)
