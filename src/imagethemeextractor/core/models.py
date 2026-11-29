"""Domain models for ImageThemeExtractor."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

RGB = tuple[int, int, int]

MIN_COLORS: int = 2
MAX_COLORS: int = 16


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


@dataclass(frozen=True)
class ExtractionConfig:
    """Configuration for extracting a theme palette from an image."""

    num_colors: int = 4
    weights: DistributionWeights = DistributionWeights.BALANCED
    seed: int = 42
    theme_bias: ThemeBias = ThemeBias.OFF

    def __post_init__(self) -> None:
        if not (MIN_COLORS <= self.num_colors <= MAX_COLORS):
            raise ValueError(
                f"num_colors must be between {MIN_COLORS} and {MAX_COLORS}, got {self.num_colors}"
            )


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
class PaletteResult:
    """Extracted raw palette colors and their cluster prominences."""

    raw_colors: list[RGB]
    prominences: list[float]
    config: ExtractionConfig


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
