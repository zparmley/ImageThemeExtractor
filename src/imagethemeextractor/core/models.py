"""Domain models for ImageThemeExtractor."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

RGB = tuple[int, int, int]

MIN_COLORS: int = 2
MAX_COLORS: int = 16
TERMINAL_SLOT_COUNT: int = 22  # background, foreground, 16 ANSI colors, cursor pair, selection pair
DEFAULT_EXCLUSION_THRESHOLD: float = 0.10


class ThemeBias(str, Enum):
    """Optional light/dark bias for extraction and semantic role assignment."""

    OFF = "off"
    LIGHT = "light"
    DARK = "dark"


def _clamp_unit(value: float) -> float:
    return max(-1.0, min(1.0, float(value)))


@dataclass(frozen=True)
class DistributionWeights:
    """Tri-axis weights controlling palette extraction distribution."""

    dominant: float
    disparate: float
    gradient: float

    BALANCED: ClassVar[DistributionWeights]

    def normalized(self) -> DistributionWeights:
        """Return non-negative weights normalized to sum to 1.0."""
        d = max(0.0, float(self.dominant))
        s = max(0.0, float(self.disparate))
        g = max(0.0, float(self.gradient))
        total = d + s + g
        if total <= 1e-12:
            return DistributionWeights(1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0)
        if abs(total - 1.0) <= 1e-12:
            return DistributionWeights(d, s, g)
        return DistributionWeights(d / total, s / total, g / total)


DistributionWeights.BALANCED = DistributionWeights(1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0)


class ExtractionDriver(str, Enum):
    """What drives color selection.

    BALANCE: pick N colors for the image's overall balance (the Dominant / Disparate /
    Gradient triangle), then assign semantic roles to them.
    SLOTS: fill each semantic role directly from the image; the triangle ranks candidates
    within each role.
    TERMINAL: fill the 22 terminal slots (background, foreground, ANSI 0-15, cursor,
    selection) directly from the image. The palette size is fixed; `num_colors` is unused.
    """

    BALANCE = "balance"
    SLOTS = "slots"
    TERMINAL = "terminal"


@dataclass(frozen=True)
class ExtractionConfig:
    """Configuration for extracting a theme palette from an image."""

    num_colors: int = 4
    weights: DistributionWeights = DistributionWeights.BALANCED
    seed: int = 42
    theme_bias: ThemeBias = ThemeBias.OFF
    driver: ExtractionDriver = ExtractionDriver.BALANCE

    def __post_init__(self) -> None:
        object.__setattr__(self, "driver", ExtractionDriver(self.driver))
        if not (MIN_COLORS <= self.num_colors <= MAX_COLORS):
            raise ValueError(
                f"num_colors must be between {MIN_COLORS} and {MAX_COLORS}, got {self.num_colors}"
            )

    @property
    def palette_size(self) -> int:
        """Number of colors this config extracts: `num_colors`, or 22 for terminal slots."""
        return TERMINAL_SLOT_COUNT if self.driver is ExtractionDriver.TERMINAL else self.num_colors


@dataclass(frozen=True)
class ModifierConfig:
    """Post-extraction OKLCH adjustments in [-1.0, 1.0]."""

    warmth: float = 0.0
    saturation: float = 0.0
    lightness: float = 0.0
    depth: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "warmth", _clamp_unit(self.warmth))
        object.__setattr__(self, "saturation", _clamp_unit(self.saturation))
        object.__setattr__(self, "lightness", _clamp_unit(self.lightness))
        object.__setattr__(self, "depth", _clamp_unit(self.depth))

    def is_identity(self) -> bool:
        """Return True when all modifiers are zero."""
        return (
            abs(self.warmth) < 1e-9
            and abs(self.saturation) < 1e-9
            and abs(self.lightness) < 1e-9
            and abs(self.depth) < 1e-9
        )


@dataclass(frozen=True)
class ColorExclusion:
    """Color and OKLab perceptual distance threshold for excluding matching pixels."""

    color: RGB
    threshold: float = DEFAULT_EXCLUSION_THRESHOLD

    def __post_init__(self) -> None:
        r, g, b = int(self.color[0]), int(self.color[1]), int(self.color[2])
        if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
            raise ValueError(f"Color channels must be in 0..255, got {(r, g, b)}")
        object.__setattr__(self, "color", (r, g, b))
        t = float(self.threshold)
        if not math.isfinite(t) or not (0.0 <= t <= 1.0):
            raise ValueError(f"threshold must be between 0.0 and 1.0, got {self.threshold}")
        object.__setattr__(self, "threshold", t)


@dataclass(frozen=True)
class PaletteResult:
    """Extracted raw palette colors and their cluster prominences."""

    raw_colors: list[RGB]
    prominences: list[float]
    config: ExtractionConfig
    roles: tuple[str, ...] | None = None  # set by slot-driven extraction: role of each color


@dataclass(frozen=True)
class ThemeAssignment:
    """Semantic UI role mapping for an extracted palette of 2..16 colors."""

    background: RGB
    text: RGB
    accent: RGB | None
    surface: RGB | None
    accent_secondary: RGB | None
    muted_text: RGB | None
    border: RGB | None
    highlight: RGB | None
    index_by_role: dict[str, int]
    role_by_index: list[str]
    accent_tertiary: RGB | None = None
    surface_secondary: RGB | None = None
    divider: RGB | None = None
    shadow: RGB | None = None
    accent_quaternary: RGB | None = None
    surface_tertiary: RGB | None = None
    muted_secondary: RGB | None = None
    border_secondary: RGB | None = None
