"""JSON preset models and local persistence store."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from imagethemeextractor.core.app_paths import default_presets_dir
from imagethemeextractor.core.models import (
    RGB,
    DistributionWeights,
    ExtractionConfig,
    ExtractionDriver,
    ModifierConfig,
    ThemeBias,
)
from imagethemeextractor.core.theme_roles import active_roles_for_count

def _validate_rgb(item: Any) -> RGB:
    if not isinstance(item, (list, tuple)) or len(item) != 3:
        raise ValueError(f"Invalid RGB entry: {item!r}")
    r, g, b = int(item[0]), int(item[1]), int(item[2])
    if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
        raise ValueError(f"RGB channels out of range 0..255: {(r, g, b)}")
    return (r, g, b)


@dataclass(frozen=True)
class ThemePreset:
    """Saved extraction/modifier configuration and optional extracted palette."""

    name: str
    extraction: ExtractionConfig
    modifiers: ModifierConfig
    colors: list[RGB] | None = None
    role_by_index: list[str] | None = None
    schema_version: int = 1

    def __post_init__(self) -> None:
        cleaned = self.name.strip()
        if not cleaned:
            raise ValueError("Preset name cannot be empty")
        object.__setattr__(self, "name", cleaned)

        if self.colors is not None:
            if len(self.colors) != self.extraction.num_colors:
                raise ValueError(
                    f"Preset colors count ({len(self.colors)}) must match num_colors ({self.extraction.num_colors})"
                )
            validated_colors = [_validate_rgb(c) for c in self.colors]
            object.__setattr__(self, "colors", validated_colors)

        if self.role_by_index is not None:
            expected = set(active_roles_for_count(self.extraction.num_colors))
            if len(self.role_by_index) != self.extraction.num_colors or set(self.role_by_index) != expected:
                raise ValueError("Preset role_by_index must match active roles for num_colors")
            object.__setattr__(self, "role_by_index", list(self.role_by_index))

    def to_dict(self) -> dict[str, Any]:
        """Serialize preset to a JSON-compatible dictionary."""
        w = self.extraction.weights.normalized()
        payload: dict[str, Any] = {
            "schema_version": self.schema_version,
            "name": self.name,
            "extraction": {
                "num_colors": self.extraction.num_colors,
                "weights": {
                    "dominant": w.dominant,
                    "disparate": w.disparate,
                    "gradient": w.gradient,
                },
                "seed": self.extraction.seed,
                "theme_bias": self.extraction.theme_bias.value,
                "driver": self.extraction.driver.value,
            },
            "modifiers": {
                "warmth": self.modifiers.warmth,
                "saturation": self.modifiers.saturation,
                "lightness": self.modifiers.lightness,
                "depth": self.modifiers.depth,
            },
        }
        if self.colors is not None:
            payload["colors"] = [[r, g, b] for r, g, b in self.colors]
        if self.role_by_index is not None:
            payload["role_by_index"] = list(self.role_by_index)
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ThemePreset:
        """Deserialize and validate a preset dictionary."""
        if not isinstance(data, dict):
            raise ValueError("Preset payload must be a JSON object")

        name = str(data.get("name", "")).strip()
        ext_data = data.get("extraction", {})
        mod_data = data.get("modifiers", {})
        w_data = ext_data.get("weights", {})

        weights = DistributionWeights(
            dominant=float(w_data.get("dominant", 1.0 / 3.0)),
            disparate=float(w_data.get("disparate", 1.0 / 3.0)),
            gradient=float(w_data.get("gradient", 1.0 / 3.0)),
        ).normalized()

        bias_raw = str(ext_data.get("theme_bias", ThemeBias.OFF.value)).strip().lower()
        theme_bias = ThemeBias(bias_raw)

        extraction = ExtractionConfig(
            num_colors=int(ext_data.get("num_colors", 4)),
            weights=weights,
            seed=int(ext_data.get("seed", 42)),
            theme_bias=theme_bias,
            driver=ExtractionDriver(str(ext_data.get("driver", ExtractionDriver.BALANCE.value)).strip().lower()),
        )
        modifiers = ModifierConfig(
            warmth=float(mod_data.get("warmth", 0.0)),
            saturation=float(mod_data.get("saturation", 0.0)),
            lightness=float(mod_data.get("lightness", 0.0)),
            depth=float(mod_data.get("depth", 0.0)),
        )

        raw_colors = data.get("colors")
        colors = [_validate_rgb(c) for c in raw_colors] if raw_colors is not None else None

        raw_roles = data.get("role_by_index")
        roles = [str(r) for r in raw_roles] if raw_roles is not None else None

        return cls(
            name=name,
            extraction=extraction,
            modifiers=modifiers,
            colors=colors,
            role_by_index=roles,
            schema_version=int(data.get("schema_version", 1)),
        )


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", name.strip().lower()).strip("-_")
    return slug or "preset"


class PresetStore:
    """Reads and writes ThemePreset JSON files inside a directory."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = Path(directory) if directory is not None else default_presets_dir()

    def _path_for_name(self, name: str) -> Path:
        return self.directory / f"{_slugify(name)}.json"

    def _find_path(self, name: str) -> Path | None:
        if not self.directory.exists():
            return None
        target = name.strip()
        for path in sorted(self.directory.glob("*.json")):
            try:
                preset = ThemePreset.from_dict(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                continue
            if preset.name == target:
                return path
        slug_candidate = self._path_for_name(target)
        return slug_candidate if slug_candidate.exists() else None

    def list_presets(self) -> list[ThemePreset]:
        """Return all valid saved presets sorted case-insensitively by name."""
        if not self.directory.exists():
            return []
        presets: list[ThemePreset] = []
        for path in sorted(self.directory.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                presets.append(ThemePreset.from_dict(data))
            except Exception:
                continue
        presets.sort(key=lambda p: p.name.lower())
        return presets

    def save_preset(self, preset: ThemePreset) -> Path:
        """Persist a ThemePreset to JSON and return the written path."""
        self.directory.mkdir(parents=True, exist_ok=True)
        existing = self._find_path(preset.name)
        path = existing if existing is not None else self._path_for_name(preset.name)
        path.write_text(json.dumps(preset.to_dict(), indent=2), encoding="utf-8")
        return path

    def load_preset(self, name: str) -> ThemePreset:
        """Load a saved preset by exact name or filename slug."""
        path = self._find_path(name)
        if path is None or not path.exists():
            raise FileNotFoundError(f"Preset not found: {name}")
        return ThemePreset.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def delete_preset(self, name: str) -> bool:
        """Delete a saved preset if present, returning True when removed."""
        path = self._find_path(name)
        if path is None or not path.exists():
            return False
        path.unlink()
        return True
