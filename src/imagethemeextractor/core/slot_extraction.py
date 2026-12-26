"""PROTOTYPE: slot-driven extraction for a terminal (Ghostty) theme.

Instead of extracting N balanced colors and mapping them onto slots afterwards, ask the
image directly for the best color for each named slot.

- Background / foreground: the most prominent calm light (or dark) region of the image,
  pushed to terminal-safe lightness while keeping its hue.
- ANSI hue slots (red, green, yellow, blue, magenta, cyan): the image's own pixels within
  the slot's hue band, summarised to one representative color ("found").
  If the image has none, one is "invented" by one of two strategies:
    * "nudge": take the populated image hue nearest the target and rotate only its hue
      until it is just inside the slot's band. Lightness and chroma stay the image's own.
    * "stats": make a color at the target hue with the image's median lightness and chroma.
- The triangle picks among each slot's candidates: Dominant takes the most common,
  Disparate the most vivid and separate, Gradient the one closest to the set's tonal centre.
- Every ANSI color is made legible against the background (4.5:1), as in the regular
  Ghostty export, then close pairs are pushed apart (OKLab distance >= 0.08).

Works in OKLCH (perceptually even hue rotation; L and C stay put while H moves).
No UI, recipe or CLI wiring yet.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image

from imagethemeextractor.core.color_space import (
    oklab_to_oklch,
    oklch_to_srgb_gamut_mapped,
    srgb_to_oklab,
    wcag_contrast_ratio,
)
from imagethemeextractor.core.extractor import _kmeans_oklab, load_image_pixels
from imagethemeextractor.core.ghostty import (
    ANSI_HUES,
    BRIGHT_CHROMA_SCALE,
    BRIGHT_LIGHTNESS_SHIFT,
    CURSOR_CONTRAST,
    SELECTION_TEXT_CONTRAST,
    TEXT_CONTRAST,
    _legible,
    _mix,
    bright_black,
)
from imagethemeextractor.core.models import RGB, DistributionWeights, ThemeBias

InventStrategy = Literal["nudge", "stats"]

BAND_DEGREES = 22.0  # pixels within this of a slot hue count as that slot's color
LAND_DEGREES = 5.0  # a nudged hue lands this far from the target, on the image's side
MIN_PIXEL_CHROMA = 0.035  # below this a pixel is grey and has no usable hue
MIN_BAND_SHARE = 0.003  # a hue needs 0.3% of sampled pixels to count as present
MIN_SLOT_CHROMA = 0.05  # floor so a nudged near-grey still reads as its hue
MIN_SLOT_DISTANCE = 0.08  # OKLab distance below which two ANSI colors read as the same
MAX_PAST_LEGIBLE = 0.10  # an ANSI color may sit at most this much L past the 4.5:1 point; deeper loses its hue
BG_LIGHT_L, BG_DARK_L = 0.95, 0.22
FG_LIGHT_L, FG_DARK_L = 0.28, 0.90
BG_MAX_CHROMA, FG_MAX_CHROMA = 0.03, 0.04


@dataclass(frozen=True)
class SlotColor:
    rgb: RGB
    source: Literal["found", "nudged", "invented", "derived"]
    note: str = ""


@dataclass(frozen=True)
class TerminalSlots:
    palette: list[SlotColor]  # 16 ANSI colors
    background: SlotColor
    foreground: SlotColor
    cursor: SlotColor
    cursor_text: SlotColor
    selection_background: SlotColor
    selection_foreground: SlotColor

    def as_ghostty_colors(self) -> dict[str, object]:
        """Same shape as `ghostty.ghostty_colors`, so `format_ghostty`-style output works."""
        return {
            "palette": [s.rgb for s in self.palette],
            "background": self.background.rgb,
            "foreground": self.foreground.rgb,
            "cursor-color": self.cursor.rgb,
            "cursor-text": self.cursor_text.rgb,
            "selection-background": self.selection_background.rgb,
            "selection-foreground": self.selection_foreground.rgb,
        }

    def slot_colors(self) -> list[SlotColor]:
        """All 22 slots in `theme_roles.TERMINAL_ROLES` order (the swatch order)."""
        return [
            self.background,
            self.foreground,
            *self.palette,
            self.cursor,
            self.cursor_text,
            self.selection_background,
            self.selection_foreground,
        ]


def _hue_dist(h_rad: np.ndarray | float, target_deg: float) -> np.ndarray | float:
    d = np.abs((np.degrees(h_rad) - target_deg + 180.0) % 360.0 - 180.0)
    return d


def _anchor(lch_c: np.ndarray, weights: np.ndarray, light: bool) -> tuple[float, float, float]:
    """Most prominent calm cluster at the light (or dark) end of the image."""
    L = lch_c[:, 0]
    end = L >= np.quantile(L, 0.6) if light else L <= np.quantile(L, 0.4)
    calm = 1.0 / (1.0 + 12.0 * lch_c[:, 1])
    extremity = L if light else 1.0 - L
    score = np.where(end, weights * calm * (0.5 + extremity), -1.0)
    i = int(np.argmax(score))
    return float(L[i]), float(lch_c[i, 1]), float(lch_c[i, 2])


@dataclass
class _Pool:
    """Where one ANSI slot's color comes from, before the triangle picks among candidates."""

    slot: int
    kind: Literal["found", "nudged", "invented"]
    note: str
    share: float  # fraction of sampled pixels backing this slot
    cands: np.ndarray  # (k, 3) OKLCH candidates, already rotated/floored for nudged slots
    weights: np.ndarray  # (k,) candidate share within the pool


def _sub_clusters(lab: np.ndarray, seed: int) -> tuple[np.ndarray, np.ndarray]:
    k = int(min(5, max(1, len(lab) // 40)))
    centres, w = _kmeans_oklab(lab, k_clusters=k, seed=seed)
    return oklab_to_oklch(centres), w


def _slot_pool(
    slot: int,
    target: float,
    lab: np.ndarray,
    lch: np.ndarray,
    chromatic: np.ndarray,
    invent: InventStrategy,
    taken: list[float],
    seed: int,
) -> _Pool:
    n = len(lch)
    band = chromatic & (_hue_dist(lch[:, 2], target) <= BAND_DEGREES)
    if band.sum() >= MIN_BAND_SHARE * n:
        cands, w = _sub_clusters(lab[band], seed)
        return _Pool(slot, "found", f"{100 * band.sum() / n:.1f}% of pixels", band.sum() / n, cands, w)

    if not chromatic.any():
        cand = np.array([[float(np.median(lch[:, 0])), MIN_SLOT_CHROMA, math.radians(target)]])
        return _Pool(slot, "invented", "no hues in image", 0.0, cand, np.ones(1))

    if invent == "stats":
        L = float(np.median(lch[chromatic, 0]))
        C = float(np.clip(np.median(lch[chromatic, 1]), MIN_SLOT_CHROMA, 0.16))
        return _Pool(slot, "invented", "image median L/C", 0.0, np.array([[L, C, math.radians(target)]]), np.ones(1))

    # nudge: nearest populated hue (10° bins), preferring hues no other slot already used
    hues = np.degrees(lch[chromatic, 2]) % 360.0
    counts, edges = np.histogram(hues, bins=36, range=(0.0, 360.0))
    centres = (edges[:-1] + edges[1:]) / 2.0
    populated = counts >= MIN_BAND_SHARE * n
    if not populated.any():
        populated = counts == counts.max()
    d = np.array([float(_hue_dist(math.radians(c), target)) for c in centres])
    reuse_penalty = np.array([20.0 if any(float(_hue_dist(math.radians(c), t)) < 15 for t in taken) else 0.0 for c in centres])
    centre = float(centres[int(np.argmin(np.where(populated, d + reuse_penalty, np.inf)))])
    donor = chromatic & (_hue_dist(lch[:, 2], centre) <= 11.0)
    cands, w = _sub_clusters(lab[donor], seed)
    # Keep nudged colors at least as vivid as the image's typical hue, so slots stay distinct,
    # then rotate each candidate to land just inside the slot's band on the donor's side.
    floor = max(MIN_SLOT_CHROMA, float(np.percentile(lch[chromatic, 1], 60)))
    cands = cands.copy()
    cands[:, 1] = np.maximum(cands[:, 1], floor)
    signed = (target - centre + 180.0) % 360.0 - 180.0
    cands[:, 2] = math.radians(target - math.copysign(LAND_DEGREES, signed))
    return _Pool(slot, "nudged", f"rotated {abs(signed) - LAND_DEGREES:.0f}° from {centre:.0f}°", donor.sum() / n, cands, w)


def _lab_of(lch_row: np.ndarray) -> np.ndarray:
    L, C, H = (float(v) for v in lch_row)
    return np.array([L, C * math.cos(H), C * math.sin(H)])


def _choose(
    pools: list[_Pool], weights: DistributionWeights, anchors_lab: list[np.ndarray]
) -> dict[int, np.ndarray]:
    """Pick one candidate per slot with the triangle.

    Dominant: the most common sub-cluster. Disparate: vivid and far from colors already
    chosen (and from background/foreground). Gradient: closest to the slots' shared tonal
    centre, so the set reads as one even family.
    """
    w = weights.normalized()
    pooled = [p for p in pools if p.kind != "invented"]
    if pooled:
        reps = np.array([p.cands[int(np.argmax(p.weights))] for p in pooled])
        centre_l, centre_c = float(np.median(reps[:, 0])), float(np.median(reps[:, 1]))
    else:
        centre_l, centre_c = 0.6, 0.08
    chosen: dict[int, np.ndarray] = {}
    chosen_lab = list(anchors_lab)
    for pool in sorted(pools, key=lambda p: -p.share):  # best-backed slots choose first
        c = pool.cands
        freq = pool.weights / max(float(pool.weights.max()), 1e-9)
        chroma = c[:, 1] / max(float(c[:, 1].max()), 1e-9)
        labs = np.array([_lab_of(row) for row in c])
        dist = np.array([min(float(np.linalg.norm(l - a)) for a in chosen_lab) for l in labs])
        distinct = dist / max(float(dist.max()), 1e-9)
        cohesion = np.exp(-(((c[:, 0] - centre_l) / 0.12) ** 2) - (((c[:, 1] - centre_c) / 0.05) ** 2))
        score = (
            w.dominant * freq
            + w.disparate * (0.55 * distinct + 0.45 * chroma)
            + w.gradient * (0.70 * cohesion + 0.30 * freq)
        )
        score = np.where(pool.weights >= 0.08, score, score - 1.0)  # ignore specks within the pool
        best = c[int(np.argmax(score))]
        chosen[pool.slot] = best
        chosen_lab.append(_lab_of(best))
    return chosen


def _ok_distance(a: RGB, b: RGB) -> float:
    return float(np.linalg.norm(srgb_to_oklab(np.array(a, dtype=np.uint8)) - srgb_to_oklab(np.array(b, dtype=np.uint8))))


def _separate(
    lch_by_slot: dict[int, list[float]],
    rgb_by_slot: dict[int, RGB],
    rank: dict[int, tuple[int, float]],
    fg: RGB,
    bg: RGB,
    away: float,
    max_chroma: float,
    fixed: frozenset[int] = frozenset(),
) -> dict[int, str]:
    """Push apart ANSI colors (and any that look like the foreground) closer than MIN_SLOT_DISTANCE.

    The weaker slot of a close pair moves (invented < nudged < found, then smaller pixel
    share): first onto its exact target hue, then more chroma, then lightness away from the
    other color, always staying legible on the background.
    """
    notes: dict[int, str] = {}
    for _ in range(60):
        pairs = []
        slots = sorted(rgb_by_slot)
        for i, a in enumerate(slots):
            if a not in fixed:
                pairs.append((_ok_distance(rgb_by_slot[a], fg), a, None))
            for b in slots[i + 1 :]:
                if not (a in fixed and b in fixed):  # locked colors never move
                    pairs.append((_ok_distance(rgb_by_slot[a], rgb_by_slot[b]), a, b))
        if not pairs:
            break
        d, a, b = min(pairs, key=lambda t: t[0])
        if d >= MIN_SLOT_DISTANCE:
            break
        if b is not None and a in fixed:
            mover = b
        elif b is not None and b in fixed:
            mover = a
        else:
            mover = a if b is None or rank[a] < rank[b] else b
        other_rgb = fg if b is None else rgb_by_slot[a if mover == b else b]
        L, C, H = lch_by_slot[mover]
        target = math.radians(ANSI_HUES[mover])
        gap = (target - H + math.pi) % (2 * math.pi) - math.pi
        if abs(gap) > math.radians(1.0):
            H += math.copysign(min(abs(gap), math.radians(5.0)), gap)
            step = "hue"
        elif C < max_chroma:
            C = min(max_chroma, C + 0.015)
            step = "chroma"
        else:
            other_l = float(oklab_to_oklch(srgb_to_oklab(np.array(other_rgb, dtype=np.uint8)))[0])
            L = min(1.0, max(0.0, L + (0.03 if L >= other_l else -0.03)))
            step = "lightness"
        rgb, L = _legible(L, C, H, bg, TEXT_CONTRAST, away)
        lch_by_slot[mover] = [L, C, H]
        rgb_by_slot[mover] = rgb
        notes[mover] = f"separated ({step})"
    return notes


def extract_terminal_slots(
    source: Path | str | Image.Image,
    bias: ThemeBias = ThemeBias.DARK,
    invent: InventStrategy = "nudge",
    *,
    weights: DistributionWeights | None = None,
    keep_mask: Image.Image | None = None,
    seed: int = 42,
    locked: dict[int, RGB] | None = None,
) -> TerminalSlots:
    """Fill every terminal slot from the image. `bias` OFF follows the image's average lightness.

    `locked` maps a 0-based index in `theme_roles.TERMINAL_ROLES` order (0 background,
    1 foreground, 2-9 ANSI 0-7, 10-17 ANSI 8-15, 18 cursor, 19 cursor text, 20-21 selection)
    to a color that slot keeps; the other slots are fitted around it.
    """
    pins = {i: tuple(int(v) for v in rgb) for i, rgb in (locked or {}).items() if 0 <= i < 22}

    def pinned(index: int, default: SlotColor) -> SlotColor:
        return SlotColor(pins[index], "found", "locked") if index in pins else default  # type: ignore[arg-type]

    pixels = load_image_pixels(source, keep_mask=keep_mask)
    lab = srgb_to_oklab(pixels)
    lch = oklab_to_oklch(lab)
    centres, cluster_w = _kmeans_oklab(lab, k_clusters=48, seed=seed)
    lch_c = oklab_to_oklch(centres)

    if bias is ThemeBias.OFF:
        light = float(np.median(lch[:, 0])) >= 0.6
    else:
        light = bias is ThemeBias.LIGHT
    away = -1.0 if light else 1.0

    bl, bc, bh = _anchor(lch_c, cluster_w, light)
    fl, fc, fh = _anchor(lch_c, cluster_w, not light)
    bg_rgb = oklch_to_srgb_gamut_mapped(BG_LIGHT_L if light else BG_DARK_L, min(bc, BG_MAX_CHROMA), bh)
    fg_rgb = oklch_to_srgb_gamut_mapped(FG_LIGHT_L if light else FG_DARK_L, min(fc, FG_MAX_CHROMA), fh)
    background = pinned(0, SlotColor(bg_rgb, "found", f"calm {'light' if light else 'dark'} region L{bl:.2f}"))
    foreground = pinned(1, SlotColor(fg_rgb, "found", f"calm {'dark' if light else 'light'} region L{fl:.2f}"))
    bg_rgb, fg_rgb = background.rgb, foreground.rgb

    dark_end, light_end = (fg_rgb, bg_rgb) if light else (bg_rgb, fg_rgb)
    palette: list[SlotColor | None] = [None] * 16
    palette[0] = pinned(2, SlotColor(_mix(dark_end, light_end, 0.12), "derived", "fg/bg blend"))
    palette[8] = pinned(10, SlotColor(bright_black(bg_rgb, dark_end, light_end), "derived", "fg/bg blend, readable as dim text"))
    palette[7] = pinned(9, SlotColor(_mix(light_end, dark_end, 0.14), "derived", "fg/bg blend"))
    palette[15] = pinned(17, SlotColor(_mix(light_end, dark_end, 0.04), "derived", "fg/bg blend"))

    chromatic = lch[:, 1] >= MIN_PIXEL_CHROMA
    pools: list[_Pool] = []
    taken: list[float] = []
    locked_ansi = {slot: pins[slot + 2] for slot in ANSI_HUES if slot + 2 in pins}
    for slot, target in ANSI_HUES.items():
        if slot in locked_ansi:
            continue
        pool = _slot_pool(slot, target, lab, lch, chromatic, invent, taken, seed)
        pools.append(pool)
        taken.append(math.degrees(float(pool.cands[int(np.argmax(pool.weights)), 2])) % 360.0)

    # Distance from the background is not a virtue here (legibility is enforced separately),
    # so only the foreground (and locked ANSI colors) count as existing colors to stay away from.
    anchors = [srgb_to_oklab(np.array(c, dtype=np.uint8)) for c in (fg_rgb, *locked_ansi.values())]
    chosen = _choose(pools, weights or DistributionWeights.BALANCED, anchors)

    lch_by_slot: dict[int, list[float]] = {}
    rgb_by_slot: dict[int, RGB] = {}
    bg_l = float(oklab_to_oklch(srgb_to_oklab(np.array(bg_rgb, dtype=np.uint8)))[0])
    for slot, (L, C, H) in chosen.items():
        _, threshold = _legible(bg_l, float(C), float(H), bg_rgb, TEXT_CONTRAST, away)
        if (float(L) - threshold) * away > MAX_PAST_LEGIBLE:
            L = threshold + MAX_PAST_LEGIBLE * away  # e.g. a shadow-dark red lifted back to a readable red
        rgb, L = _legible(float(L), float(C), float(H), bg_rgb, TEXT_CONTRAST, away)
        lch_by_slot[slot], rgb_by_slot[slot] = [L, float(C), float(H)], rgb
    for slot, rgb in locked_ansi.items():
        lch_by_slot[slot] = [float(v) for v in oklab_to_oklch(srgb_to_oklab(np.array(rgb, dtype=np.uint8)))]
        rgb_by_slot[slot] = rgb  # type: ignore[assignment]
    kind_rank = {"invented": 0, "nudged": 1, "found": 2}
    rank = {p.slot: (kind_rank[p.kind], p.share) for p in pools}
    rank.update({slot: (3, 1.0) for slot in locked_ansi})
    max_chroma = max(0.12, float(np.percentile(lch[chromatic, 1], 90)) + 0.04) if chromatic.any() else 0.10
    separated = _separate(
        lch_by_slot, rgb_by_slot, rank, fg_rgb, bg_rgb, away, max_chroma, fixed=frozenset(locked_ansi)
    )

    kinds = {p.slot: (p.kind, p.note) for p in pools}
    kinds.update({slot: ("found", "locked") for slot in locked_ansi})
    for slot in ANSI_HUES:
        kind, note = kinds[slot]
        L, C, H = lch_by_slot[slot]
        note = note + (f"; {separated[slot]}" if slot in separated else "")
        palette[slot] = SlotColor(rgb_by_slot[slot], kind, note)  # type: ignore[arg-type]
        bright_l = min(1.0, max(0.0, L + BRIGHT_LIGHTNESS_SHIFT * away))
        bright = SlotColor(oklch_to_srgb_gamut_mapped(bright_l, C * BRIGHT_CHROMA_SCALE, H), kind, "bright")  # type: ignore[arg-type]
        palette[slot + 8] = pinned(slot + 10, bright)

    # Cursor: the image's most salient vivid cluster (vivid and not tiny). Large dull
    # regions would otherwise win on size alone, so they only count when nothing is vivid.
    salience = lch_c[:, 1] * np.sqrt(cluster_w)
    vivid = lch_c[:, 1] >= MIN_SLOT_CHROMA
    if vivid.any():
        salience = np.where(vivid, salience, -1.0)
    ci = int(np.argmax(salience))
    cursor_rgb, _ = _legible(float(lch_c[ci, 0]), float(lch_c[ci, 1]), float(lch_c[ci, 2]), bg_rgb, CURSOR_CONTRAST, away)
    cursor = pinned(18, SlotColor(cursor_rgb, "found", "most salient color"))
    cursor_rgb = cursor.rgb
    cursor_text = pinned(19, SlotColor(bg_rgb if wcag_contrast_ratio(cursor_rgb, bg_rgb) >= wcag_contrast_ratio(cursor_rgb, fg_rgb) else fg_rgb, "derived"))

    # Selection: background tinted toward the cursor color, backing off until text stays readable.
    t = 0.30
    selection = _mix(bg_rgb, cursor_rgb, t)
    while wcag_contrast_ratio(fg_rgb, selection) < SELECTION_TEXT_CONTRAST and t > 0.05:
        t -= 0.05
        selection = _mix(bg_rgb, cursor_rgb, t)

    return TerminalSlots(
        palette=palette,  # type: ignore[arg-type]
        background=background,
        foreground=foreground,
        cursor=cursor,
        cursor_text=cursor_text,
        selection_background=pinned(20, SlotColor(selection, "derived", "bg tinted toward cursor")),
        selection_foreground=pinned(21, SlotColor(fg_rgb, "derived")),
    )


# ---------------------------------------------------------------------------
# UI-roles slot set (JSON / CSS / Python exports)
# ---------------------------------------------------------------------------
#
# Each semantic role is a target with a constraint, mirroring `theme_roles.assign_theme_roles`.
# A role takes the image cluster that needs the least change to meet its constraint, then
# nudges it the rest of the way in OKLCH (lightness to the constraint, chroma capped for
# neutral roles). Hue, and so the photo's tint, stays the cluster's own. The triangle ranks
# the clusters that fit; distinctness is enforced while choosing.

CHROMATIC_ROLES = {"Accent", "Accent 2", "Highlight", "Accent 3", "Accent 4"}
MIN_ACCENT_DISTANCE = 0.08  # OKLab distance between accent-like roles
MIN_ROLE_DISTANCE = 0.02  # any two roles; keeps every exported color distinct
ACCENT_HUE_SPREAD = 50.0  # accents within this many degrees of each other are penalised


@dataclass(frozen=True)
class _RoleSpec:
    kind: Literal["lightness", "step", "contrast", "free"]
    ref: str | None = None  # role the contrast/step is measured against
    lo: float = 0.0
    hi: float = 0.0
    chroma_cap: float | None = None


def _role_specs(light: bool) -> dict[str, _RoleSpec]:
    return {
        "Background": _RoleSpec("lightness", lo=0.90 if light else 0.12, hi=0.98 if light else 0.24, chroma_cap=0.04),
        "Text": _RoleSpec("contrast", "Background", 10.0, 21.0, chroma_cap=0.05),
        "Accent": _RoleSpec("contrast", "Background", 3.0, 6.0),
        "Surface": _RoleSpec("step", "Background", 0.025, 0.07, chroma_cap=0.05),
        "Accent 2": _RoleSpec("contrast", "Background", 3.0, 6.0),
        "Muted": _RoleSpec("contrast", "Background", 3.5, 4.6, chroma_cap=0.08),
        "Border": _RoleSpec("contrast", "Surface", 2.0, 3.0, chroma_cap=0.06),
        "Highlight": _RoleSpec("free"),
        "Accent 3": _RoleSpec("contrast", "Background", 3.0, 6.0),
        "Surface 2": _RoleSpec("step", "Background", 0.07, 0.11, chroma_cap=0.05),
        "Divider": _RoleSpec("contrast", "Surface", 1.3, 1.6, chroma_cap=0.05),
        # Shadow is darker than Background in both modes (the old assignment used the lightest
        # leftover under Dark bias); in a dark theme that makes it near-black.
        "Shadow": _RoleSpec("lightness", lo=0.18 if light else 0.03, hi=0.32 if light else 0.09, chroma_cap=0.04),
        "Accent 4": _RoleSpec("contrast", "Background", 3.0, 6.0),
        "Surface 3": _RoleSpec("step", "Background", 0.11, 0.15, chroma_cap=0.05),
        "Muted 2": _RoleSpec("contrast", "Background", 2.2, 3.0, chroma_cap=0.08),
        "Border 2": _RoleSpec("contrast", "Surface", 3.0, 4.0, chroma_cap=0.06),
    }


def _l_at_contrast(C: float, H: float, ref: RGB, ratio: float, direction: float) -> float:
    """Lightness, moving from `ref` in `direction`, where contrast with `ref` reaches `ratio`."""
    ref_l = float(oklab_to_oklch(srgb_to_oklab(np.array(ref, dtype=np.uint8)))[0])
    end = 1.0 if direction > 0 else 0.0
    if wcag_contrast_ratio(oklch_to_srgb_gamut_mapped(end, C, H), ref) < ratio:
        return end
    lo, hi = ref_l, end
    for _ in range(22):
        mid = 0.5 * (lo + hi)
        if wcag_contrast_ratio(oklch_to_srgb_gamut_mapped(mid, C, H), ref) < ratio:
            lo = mid
        else:
            hi = mid
    return hi


def _fit_role(spec: _RoleSpec, lch: np.ndarray, chosen: dict[str, RGB], away: float) -> tuple[float, float, float]:
    """Nudge one candidate the least amount that satisfies the role's constraint."""
    L, C, H = (float(v) for v in lch)
    if spec.chroma_cap is not None:
        C = min(C, spec.chroma_cap)
    if spec.kind == "lightness":
        L = min(spec.hi, max(spec.lo, L))
    elif spec.kind == "step":
        ref_l = float(oklab_to_oklch(srgb_to_oklab(np.array(chosen[spec.ref], dtype=np.uint8)))[0])
        step = min(spec.hi, max(spec.lo, (L - ref_l) * away))
        L = ref_l + step * away
    elif spec.kind == "contrast":
        ref = chosen.get(spec.ref) or chosen["Background"]
        l_lo = _l_at_contrast(C, H, ref, spec.lo, away)
        l_hi = _l_at_contrast(C, H, ref, spec.hi, away)
        a, b = sorted((l_lo, l_hi))
        L = min(b, max(a, L))
    return min(1.0, max(0.0, L)), C, H


@dataclass(frozen=True)
class UiSlots:
    colors: list[RGB]
    roles: list[str]
    sources: list[SlotColor]

    def assignment(self):
        from imagethemeextractor.core.theme_roles import build_theme_assignment

        return build_theme_assignment(self.colors, self.roles)


def extract_ui_slots(
    source: Path | str | Image.Image,
    num_colors: int,
    bias: ThemeBias = ThemeBias.OFF,
    *,
    weights: DistributionWeights | None = None,
    keep_mask: Image.Image | None = None,
    seed: int = 42,
    locked: dict[int, RGB] | None = None,
) -> UiSlots:
    """Fill the active semantic roles for `num_colors` (2..16) directly from the image.

    `locked` maps a 0-based swatch index (= position in the active role order) to a color
    that role must keep; later roles are fitted around it.
    """
    from imagethemeextractor.core.theme_roles import active_roles_for_count

    roles = list(active_roles_for_count(num_colors))
    pixels = load_image_pixels(source, keep_mask=keep_mask)
    lab = srgb_to_oklab(pixels)
    centres, cluster_w = _kmeans_oklab(lab, k_clusters=64, seed=seed)
    # Drop speckle clusters, but keep small vivid ones: a small bright subject (an insect, a
    # sign) is exactly where an accent should come from, and clustering splits it thinly.
    keep = (cluster_w >= 0.0015) | ((oklab_to_oklch(centres)[:, 1] >= 0.08) & (cluster_w >= 0.0005))
    if keep.sum() >= 4:
        centres, cluster_w = centres[keep], cluster_w[keep]
    cands = oklab_to_oklch(centres)
    cand_lab = centres

    if bias is ThemeBias.OFF:
        light = float(np.median(oklab_to_oklch(lab)[:, 0])) >= 0.6
    else:
        light = bias is ThemeBias.LIGHT
    away = -1.0 if light else 1.0  # direction from Background toward Text
    specs = _role_specs(light)
    w = (weights or DistributionWeights.BALANCED).normalized()

    freq = cluster_w / float(cluster_w.max())
    chroma_n = cands[:, 1] / max(float(cands[:, 1].max()), 1e-9)
    vivid = cands[:, 1] >= MIN_PIXEL_CHROMA
    centre_l = float(np.average(cands[:, 0], weights=cluster_w))
    centre_c = float(np.average(cands[:, 1], weights=cluster_w))

    chosen: dict[str, RGB] = {}
    chosen_lab: list[np.ndarray] = []
    accent_labs: list[np.ndarray] = []
    accent_hues: list[float] = []
    used: set[int] = set()
    sources: dict[str, SlotColor] = {}
    locked_by_role = {roles[i]: tuple(int(v) for v in rgb) for i, rgb in (locked or {}).items() if 0 <= i < len(roles)}
    for role in roles:
        spec = specs[role]
        chromatic = role in CHROMATIC_ROLES
        if role in locked_by_role:
            rgb = locked_by_role[role]
            chosen[role] = rgb  # type: ignore[assignment]
            chosen_lab.append(srgb_to_oklab(np.array(rgb, dtype=np.uint8)))
            if chromatic:
                accent_labs.append(chosen_lab[-1])
                accent_hues.append(math.degrees(float(oklab_to_oklch(chosen_lab[-1])[2])) % 360.0)
            sources[role] = SlotColor(rgb, "found", "locked")  # type: ignore[arg-type]
            continue
        if role == "Shadow":
            shadow_away = -1.0  # always darker than the background
            fitted = [_fit_role(spec, c, chosen, shadow_away) for c in cands]
        else:
            fitted = [_fit_role(spec, c, chosen, away) for c in cands]
        fitted_rgb = [oklch_to_srgb_gamut_mapped(*f) for f in fitted]
        fitted_lab = np.array([srgb_to_oklab(np.array(rgb, dtype=np.uint8)) for rgb in fitted_rgb])
        change = np.linalg.norm(fitted_lab - cand_lab, axis=1)
        # Least manipulation wins. Accent-like roles tolerate more change: moving a vivid color's
        # lightness to reach 3:1 keeps its character, while settling for a dull one loses it.
        fit = np.exp(-((change / (0.25 if chromatic else 0.12)) ** 2))
        if chosen_lab:
            nearest = np.min(np.linalg.norm(fitted_lab[:, None, :] - np.array(chosen_lab)[None, :, :], axis=2), axis=1)
        else:
            nearest = np.full(len(cands), 1.0)
        distinct_n = nearest / max(float(nearest.max()), 1e-9)
        cohesion = np.exp(-(((cands[:, 0] - centre_l) / 0.15) ** 2) - (((cands[:, 1] - centre_c) / 0.06) ** 2))
        triangle = w.dominant * freq + w.disparate * (0.55 * distinct_n + 0.45 * chroma_n) + w.gradient * (0.7 * cohesion + 0.3 * freq)

        if chromatic:
            fit = fit * np.where(vivid, 1.0, 0.25)
            if role == "Highlight":
                fit = fit * (0.4 + cands[:, 1] * 3.0 + 0.4 * cands[:, 0])  # vivid and luminous
            else:
                fit = fit * (0.15 + 1.5 * chroma_n)
            if accent_hues:
                spread = np.array([min(float(_hue_dist(h, ah)) for ah in accent_hues) for h in cands[:, 2]])
                fit = fit * (0.3 + 0.7 * np.clip(spread / ACCENT_HUE_SPREAD, 0.0, 1.0))
        else:
            fit = fit * np.exp(-cands[:, 1] / 0.08)  # neutral roles prefer calm clusters

        score = fit + 0.5 * triangle
        score = np.where(nearest < MIN_ROLE_DISTANCE, score - 5.0, score)
        if chromatic and accent_labs:
            acc_near = np.min(np.linalg.norm(fitted_lab[:, None, :] - np.array(accent_labs)[None, :, :], axis=2), axis=1)
            score = np.where(acc_near < MIN_ACCENT_DISTANCE, score - 2.0, score)
        score = np.array([s - 0.5 if i in used else s for i, s in enumerate(score)])

        i = int(np.argmax(score))
        rgb = fitted_rgb[i]
        while rgb in chosen.values() or rgb in locked_by_role.values():  # exported colors must all differ
            L, C, H = fitted[i]
            fitted[i] = (min(1.0, max(0.0, L + 0.01 * away)), C, H)
            rgb = oklch_to_srgb_gamut_mapped(*fitted[i])
        chosen[role] = rgb
        chosen_lab.append(srgb_to_oklab(np.array(rgb, dtype=np.uint8)))
        used.add(i)
        if chromatic:
            accent_labs.append(chosen_lab[-1])
            accent_hues.append(math.degrees(float(cands[i, 2])) % 360.0)
        kind = "found" if change[i] < 0.03 else "nudged"
        sources[role] = SlotColor(rgb, kind, f"moved {change[i]:.3f} from a {100 * cluster_w[i]:.1f}% cluster")

    return UiSlots(colors=[chosen[r] for r in roles], roles=roles, sources=[sources[r] for r in roles])
