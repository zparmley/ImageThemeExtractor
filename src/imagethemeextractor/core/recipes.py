"""Recipe files: a portable JSON description of one complete theme run.

A recipe holds the input (a source image or a raw palette), the extraction settings,
exclusions, locks, modifiers, roles, theme name, export format and destination.
`imagethemeextractor.cli --recipe` replays it, and the GUI saves and reopens it.
Recipes are separate from presets (`core/presets.py`), which store reusable settings
without an image or output path.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from imagethemeextractor.core.color_space import rgb_to_hex
from imagethemeextractor.core.exporters import ExportFormat, export_palette
from imagethemeextractor.core.models import (
    DEFAULT_EXCLUSION_THRESHOLD,
    RGB,
    ColorExclusion,
    DistributionWeights,
    ExtractionConfig,
    ExtractionDriver,
    ModifierConfig,
    ThemeBias,
)
from imagethemeextractor.core.theme_names import apply_bias_suffix
from imagethemeextractor.core.theme_roles import TERMINAL_ROLES, expected_roles

RECIPE_KIND = "imagethemeextractor.recipe"
RECIPE_SCHEMA_VERSION = 1
RECIPE_SUFFIX = ".recipe.json"
FORMAT_KEYS: dict[str, ExportFormat] = {
    "json-rgb": ExportFormat.JSON_RGB,
    "json-hex": ExportFormat.JSON_HEX,
    "python": ExportFormat.PYTHON_RGB,
    "css": ExportFormat.CSS_VARS,
    "ghostty": ExportFormat.GHOSTTY,
    "kitty": ExportFormat.KITTY,
    "nvim": ExportFormat.NVIM,
    "halloy": ExportFormat.HALLOY,
}
MODIFIER_FIELDS = ("warmth", "saturation", "lightness", "depth")
_DEFAULT_WEIGHTS = DistributionWeights(1.0, 1.0, 1.0)


def parse_hex(value: str) -> RGB:
    """Parse `RRGGBB` or `#RRGGBB` (any case) into an RGB tuple."""
    if not isinstance(value, str):
        raise ValueError(f"Expected a six-digit hex color, got {value!r}")
    digits = value.removeprefix("#")
    if len(digits) != 6 or any(c not in "0123456789abcdefABCDEF" for c in digits):
        raise ValueError(f"Expected a six-digit hex color, got {value!r}")
    return tuple(bytes.fromhex(digits))  # type: ignore[return-value]


def format_for_destination(destination: Path) -> str:
    """The CLI's format rule: `.css` → css, `.py` → python, `.conf` → kitty, `.lua` → nvim, `.toml` → halloy,
    anything else → json-rgb."""
    return {".css": "css", ".py": "python", ".conf": "kitty", ".lua": "nvim", ".toml": "halloy"}.get(destination.suffix.lower(), "json-rgb")


def _check_rgb(rgb: Any) -> RGB:
    if not isinstance(rgb, (tuple, list)) or len(rgb) != 3:
        raise ValueError(f"Invalid RGB color: {rgb!r}")
    r, g, b = (int(c) for c in rgb)
    if not all(0 <= c <= 255 for c in (r, g, b)):
        raise ValueError(f"RGB channels out of range 0..255: {(r, g, b)}")
    return (r, g, b)


def _normalize_path(path: Path) -> Path:
    # absolute() + normpath, not resolve(): symlinked folders (macOS /var -> /private/var)
    # would otherwise produce odd relative paths.
    return Path(os.path.normpath(Path(path).expanduser().absolute()))


def _path_for_file(path: Path, base_dir: Path | None) -> str:
    """Path text to store in a recipe: relative to `base_dir` (POSIX) when possible."""
    if base_dir is None:
        return path.as_posix()
    try:
        rel = os.path.relpath(path, _normalize_path(base_dir))
    except ValueError:  # different drives on Windows
        return path.as_posix()
    return Path(rel).as_posix()


def _resolve_path(text: Any, base_dir: Path | None, key: str) -> Path:
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"Recipe {key!r} must be a non-empty path string")
    path = Path(text).expanduser()
    if not path.is_absolute() and base_dir is not None:
        path = Path(base_dir) / path
    return _normalize_path(path)


@dataclass(frozen=True)
class Recipe:
    """One complete theme run. Paths are absolute in memory.

    `locks` holds (slot, rgb) pairs with **0-based** slots, sorted by slot. The JSON file
    uses 1-based slot keys, like the CLI's `--lock`; `to_dict`/`from_dict` convert.
    """

    destination: Path
    source: Path | None = None
    palette: tuple[RGB, ...] | None = None
    num_colors: int = 4
    seed: int = 42
    theme_bias: ThemeBias = ThemeBias.OFF
    weights: DistributionWeights = _DEFAULT_WEIGHTS
    driver: ExtractionDriver = ExtractionDriver.BALANCE
    exclude_background: bool = False
    exclude_colors: tuple[ColorExclusion, ...] = ()
    locks: tuple[tuple[int, RGB], ...] = ()
    modifiers: ModifierConfig = field(default_factory=ModifierConfig)
    roles: tuple[str, ...] | None = None
    theme_name: str | None = None
    format: str | None = None
    result_colors: tuple[tuple[str, str], ...] | None = None
    created_at: str | None = None

    def __post_init__(self) -> None:
        if (self.source is None) == (self.palette is None):
            raise ValueError("A recipe needs exactly one of 'source' or 'palette'")
        object.__setattr__(self, "destination", _normalize_path(self.destination))
        if self.source is not None:
            object.__setattr__(self, "source", _normalize_path(self.source))
        if self.palette is not None:
            object.__setattr__(self, "palette", tuple(_check_rgb(c) for c in self.palette))

        if isinstance(self.num_colors, bool) or not isinstance(self.num_colors, int):
            raise ValueError(f"num_colors must be an integer, got {self.num_colors!r}")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError(f"seed must be a nonnegative integer, got {self.seed!r}")
        object.__setattr__(self, "theme_bias", ThemeBias(self.theme_bias))
        object.__setattr__(self, "driver", ExtractionDriver(self.driver))
        w = self.weights
        if any(not math.isfinite(v) or v < 0 for v in (w.dominant, w.disparate, w.gradient)):
            raise ValueError("Weights must be finite and nonnegative")
        size = ExtractionConfig(self.num_colors, self.weights, self.seed, self.theme_bias, self.driver).palette_size

        if self.palette is not None:
            if len(self.palette) != size:
                raise ValueError(
                    f"Palette has {len(self.palette)} colors but {size} are needed"
                )
            if self.exclude_background or self.exclude_colors or self.locks:
                raise ValueError("A palette cannot use background detection, color exclusions, or locks")

        object.__setattr__(self, "exclude_background", bool(self.exclude_background))
        object.__setattr__(self, "exclude_colors", tuple(self.exclude_colors))

        locks: dict[int, RGB] = {}
        for slot, rgb in self.locks:
            if not isinstance(slot, int) or not 0 <= slot < size:
                raise ValueError(f"Lock slot {slot + 1 if isinstance(slot, int) else slot!r} is out of range")
            if slot in locks:
                raise ValueError(f"Duplicate lock slot: {slot + 1}")
            locks[slot] = _check_rgb(rgb)
        object.__setattr__(self, "locks", tuple(sorted(locks.items())))

        if self.roles is not None:
            roles = tuple(str(r) for r in self.roles)
            if sorted(roles) != sorted(expected_roles(self.num_colors, self.driver)):
                raise ValueError("roles must include each active role exactly once")
            object.__setattr__(self, "roles", roles)

        if self.format is not None and self.format not in FORMAT_KEYS:
            raise ValueError(f"Unknown format {self.format!r}; expected one of {', '.join(FORMAT_KEYS)}")
        if self.theme_name is not None and not isinstance(self.theme_name, str):
            raise ValueError("theme_name must be a string")
        if self.result_colors is not None:
            object.__setattr__(
                self,
                "result_colors",
                tuple((str(role), rgb_to_hex(parse_hex(hx))) for role, hx in self.result_colors),
            )

    @property
    def extraction_config(self) -> ExtractionConfig:
        return ExtractionConfig(self.num_colors, self.weights, self.seed, self.theme_bias, self.driver)

    @property
    def lock_map(self) -> dict[int, RGB]:
        """0-based slot → color."""
        return dict(self.locks)

    def effective_theme_name(self) -> str:
        """Stored name exactly as given, else the CLI default: source stem (or 'theme')
        with the bias suffix (`_light` / `_dark`)."""
        if self.theme_name is not None:
            return self.theme_name
        stem = self.source.stem if self.source is not None else "theme"
        return apply_bias_suffix(stem, self.theme_bias)

    def effective_format(self) -> str:
        return self.format or format_for_destination(self.destination)

    def to_dict(self, base_dir: Path | None = None) -> dict[str, Any]:
        """Serialize to JSON-compatible data; paths relative to `base_dir` when possible."""
        data: dict[str, Any] = {"kind": RECIPE_KIND, "schema_version": RECIPE_SCHEMA_VERSION}
        if self.source is not None:
            data["source"] = _path_for_file(self.source, base_dir)
        else:
            data["palette"] = [rgb_to_hex(c) for c in self.palette or ()]
        data["num_colors"] = self.num_colors
        data["seed"] = self.seed
        data["theme_bias"] = self.theme_bias.value
        data["weights"] = {
            "dominant": self.weights.dominant,
            "disparate": self.weights.disparate,
            "gradient": self.weights.gradient,
        }
        data["driver"] = self.driver.value
        data["exclude_background"] = self.exclude_background
        data["exclude_colors"] = [
            {"color": rgb_to_hex(e.color), "threshold": e.threshold} for e in self.exclude_colors
        ]
        data["locks"] = {str(slot + 1): rgb_to_hex(rgb) for slot, rgb in self.locks}
        data["modifiers"] = {name: getattr(self.modifiers, name) for name in MODIFIER_FIELDS}
        if self.roles is not None:
            data["roles"] = list(self.roles)
        if self.theme_name is not None:
            data["theme_name"] = self.theme_name
        if self.format is not None:
            data["format"] = self.format
        data["destination"] = _path_for_file(self.destination, base_dir)
        if self.result_colors is not None:
            result: dict[str, Any] = {}
            if self.created_at is not None:
                result["created_at"] = self.created_at
            result["colors"] = dict(self.result_colors)
            data["result"] = result
        return data

    @classmethod
    def from_dict(cls, data: Any, base_dir: Path | None = None) -> Recipe:
        """Validate and load recipe data; relative paths resolve against `base_dir`."""
        if not isinstance(data, dict):
            raise ValueError("A recipe must be a JSON object")
        if data.get("kind") != RECIPE_KIND:
            raise ValueError(f"Not an ImageThemeExtractor recipe (expected \"kind\": \"{RECIPE_KIND}\")")
        version = data.get("schema_version")
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise ValueError(f"Invalid recipe schema_version: {version!r}")
        if version > RECIPE_SCHEMA_VERSION:
            raise ValueError(
                f"Recipe schema_version {version} is newer than this version of ImageThemeExtractor "
                f"supports ({RECIPE_SCHEMA_VERSION}). Upgrade ImageThemeExtractor."
            )
        try:
            return cls._from_valid_header(data, base_dir)
        except (TypeError, KeyError, AttributeError) as exc:
            raise ValueError(f"Invalid recipe: {exc}") from exc

    @classmethod
    def _from_valid_header(cls, data: dict[str, Any], base_dir: Path | None) -> Recipe:
        source = data.get("source")
        palette_raw = data.get("palette")
        if (source is None) == (palette_raw is None):
            raise ValueError("A recipe needs exactly one of 'source' or 'palette'")
        if "destination" not in data:
            raise ValueError("Recipe is missing 'destination'")
        palette = None
        if palette_raw is not None:
            if not isinstance(palette_raw, list):
                raise ValueError("Recipe 'palette' must be a list of hex colors")
            palette = tuple(parse_hex(c) for c in palette_raw)

        default_count = len(palette) if palette is not None else 4
        num_colors = data.get("num_colors", default_count)

        w = _object(data, "weights")
        weights = DistributionWeights(
            dominant=_number(w.get("dominant", 1.0), "weights.dominant"),
            disparate=_number(w.get("disparate", 1.0), "weights.disparate"),
            gradient=_number(w.get("gradient", 1.0), "weights.gradient"),
        )

        exclude_background = data.get("exclude_background", False)
        if not isinstance(exclude_background, bool):
            raise ValueError("Recipe 'exclude_background' must be true or false")

        exclusions_raw = data.get("exclude_colors", [])
        if not isinstance(exclusions_raw, list):
            raise ValueError("Recipe 'exclude_colors' must be a list")
        exclusions = tuple(
            ColorExclusion(
                parse_hex(_object_item(item, "exclude_colors").get("color")),
                _number(item.get("threshold", DEFAULT_EXCLUSION_THRESHOLD), "exclude_colors.threshold"),
            )
            for item in exclusions_raw
        )

        locks: list[tuple[int, RGB]] = []
        for slot_text, hx in _object(data, "locks").items():
            try:
                slot = int(slot_text)
            except ValueError:
                raise ValueError(f"Invalid lock slot: {slot_text!r}") from None
            locks.append((slot - 1, parse_hex(hx)))

        m = _object(data, "modifiers")
        modifier_values = {}
        for name in MODIFIER_FIELDS:
            value = _number(m.get(name, 0.0), f"modifiers.{name}")
            if not -1.0 <= value <= 1.0:
                raise ValueError(f"Modifier {name} must be between -1 and 1, got {value}")
            modifier_values[name] = value

        roles_raw = data.get("roles")
        if roles_raw is not None and not isinstance(roles_raw, list):
            raise ValueError("Recipe 'roles' must be a list")

        theme_name = data.get("theme_name")
        if theme_name is not None and not isinstance(theme_name, str):
            raise ValueError("Recipe 'theme_name' must be a string")

        bias_raw = data.get("theme_bias", ThemeBias.OFF.value)
        try:
            theme_bias = ThemeBias(str(bias_raw).strip().lower())
        except ValueError:
            raise ValueError(f"Invalid theme_bias {bias_raw!r}; expected off, light, or dark") from None

        driver_raw = data.get("driver", ExtractionDriver.BALANCE.value)
        try:
            driver = ExtractionDriver(str(driver_raw).strip().lower())
        except ValueError:
            raise ValueError(f"Invalid driver {driver_raw!r}; expected balance, slots, or terminal") from None

        result = data.get("result")
        result_colors = None
        created_at = None
        if isinstance(result, dict) and isinstance(result.get("colors"), dict):
            result_colors = tuple((str(k), str(v)) for k, v in result["colors"].items())
            created_at = result.get("created_at")
            created_at = str(created_at) if created_at is not None else None

        return cls(
            destination=_resolve_path(data["destination"], base_dir, "destination"),
            source=_resolve_path(source, base_dir, "source") if source is not None else None,
            palette=palette,
            num_colors=num_colors,
            seed=data.get("seed", 42),
            theme_bias=theme_bias,
            weights=weights,
            driver=driver,
            exclude_background=exclude_background,
            exclude_colors=exclusions,
            locks=tuple(locks),
            modifiers=ModifierConfig(**modifier_values),
            roles=tuple(roles_raw) if roles_raw is not None else None,
            theme_name=theme_name,
            format=data.get("format"),
            result_colors=result_colors,
            created_at=created_at,
        )


def _object(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key, {})
    if not isinstance(value, dict):
        raise ValueError(f"Recipe {key!r} must be an object")
    return value


def _object_item(item: Any, key: str) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError(f"Each entry in {key!r} must be an object")
    return item


def _number(value: Any, key: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Recipe {key} must be a number, got {value!r}")
    return float(value)


def save_recipe(recipe: Recipe, path: str | Path) -> Path:
    """Write `recipe` as indented UTF-8 JSON, with paths relative to the file's folder."""
    target = _normalize_path(Path(path))
    payload = recipe.to_dict(base_dir=target.parent)
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def load_recipe(path: str | Path) -> Recipe:
    """Read and validate a recipe file; relative paths resolve against its folder."""
    target = _normalize_path(Path(path))
    text = target.read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{target.name} is not valid JSON: {exc}") from exc
    return Recipe.from_dict(data, base_dir=target.parent)


def default_recipe_filename(theme_name: str | None) -> str:
    """`<theme_name>.recipe.json`, sanitized like `default_export_filename`."""
    raw = (theme_name or "").strip() or "theme"
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", raw).strip(" .")
    return f"{cleaned or 'theme'}{RECIPE_SUFFIX}"


def recipe_cli_args(recipe: Recipe, format_path: Callable[[Path], str]) -> list[str]:
    """CLI arguments (after the program name) that reproduce `recipe`'s export."""
    args: list[str] = []
    if recipe.source is None:
        args += ["--palette", *(bytes(rgb).hex() for rgb in recipe.palette or ())]
    else:
        w = recipe.weights
        args += ["--source", format_path(recipe.source), "--colors", str(recipe.num_colors),
                 "--seed", str(recipe.seed), "--bias", recipe.theme_bias.value, "--weights",
                 str(w.dominant), str(w.disparate), str(w.gradient)]
        if recipe.driver is not ExtractionDriver.BALANCE:
            args += ["--driver", recipe.driver.value]
        if recipe.exclude_background:
            args.append("--exclude-background")
        for excl in recipe.exclude_colors:
            args += ["--exclude-color", f"{bytes(excl.color).hex()}:{excl.threshold:g}"]
        for idx, rgb in recipe.locks:
            args += ["--lock", f"{idx + 1}={bytes(rgb).hex()}"]
    for name in MODIFIER_FIELDS:
        args += ["--" + name, str(getattr(recipe.modifiers, name))]
    if recipe.roles is not None:
        args += ["--roles", *recipe.roles]
    args += ["--theme-name=" + recipe.effective_theme_name(), "--format", recipe.effective_format(),
             "--destination", format_path(recipe.destination)]
    return args


def render_recipe(recipe: Recipe) -> str:
    """Run extraction, modifiers and role assignment, and return the export text."""
    # Imported here so that reading and writing recipes stays light (no OpenCV import).
    from PIL import Image

    from imagethemeextractor.core.background import detect_foreground
    from imagethemeextractor.core.color_exclusions import build_color_exclusion_mask, combine_keep_masks
    from imagethemeextractor.core.extractor import run_extraction
    from imagethemeextractor.core.modifiers import apply_modifiers
    from imagethemeextractor.core.theme_roles import assign_theme_roles

    config = recipe.extraction_config
    slot_roles = None
    if recipe.palette is not None:
        raw = list(recipe.palette)
    else:
        assert recipe.source is not None
        with Image.open(recipe.source) as image:
            bg_mask = detect_foreground(image) if recipe.exclude_background else None
            exclusions = list(recipe.exclude_colors)
            color_mask = build_color_exclusion_mask(image, exclusions) if exclusions else None
            mask = combine_keep_masks(bg_mask, color_mask)
            result = run_extraction(image, config, recipe.lock_map, keep_mask=mask)
            raw, slot_roles = result.raw_colors, result.roles
    colors = apply_modifiers(raw, recipe.modifiers)
    if recipe.roles is not None:
        roles = list(recipe.roles)
    elif slot_roles is not None:
        roles = list(slot_roles)  # slot-driven: each color was chosen for its role
    elif config.driver is ExtractionDriver.TERMINAL:
        roles = list(TERMINAL_ROLES)  # a saved terminal palette is already in slot order
    else:
        roles = assign_theme_roles(colors, config.theme_bias).role_by_index
    return export_palette(colors, FORMAT_KEYS[recipe.effective_format()], roles, recipe.effective_theme_name())
