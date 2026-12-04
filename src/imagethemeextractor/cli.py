"""Extract and export a theme without starting the desktop application."""

import argparse
import math
from pathlib import Path

from PIL import Image

from .core.background import detect_foreground
from .core.color_exclusions import build_color_exclusion_mask, combine_keep_masks
from .core.exporters import ExportFormat, export_palette
from .core.extractor import extract_palette
from .core.models import (
    DEFAULT_EXCLUSION_THRESHOLD,
    MAX_COLORS,
    MIN_COLORS,
    ColorExclusion,
    DistributionWeights,
    ExtractionConfig,
    ModifierConfig,
    ThemeBias,
)
from .core.modifiers import apply_modifiers
from .core.theme_names import apply_bias_suffix
from .core.theme_roles import active_roles_for_count, assign_theme_roles

FORMATS = {"json-rgb": ExportFormat.JSON_RGB, "json-hex": ExportFormat.JSON_HEX,
           "python": ExportFormat.PYTHON_RGB, "css": ExportFormat.CSS_VARS}


def _color(value):
    digits = value.removeprefix("#")
    if len(digits) != 6 or any(c not in "0123456789abcdefABCDEF" for c in digits):
        raise ValueError(f"Expected a six-digit hex color, got {value!r}")
    return tuple(bytes.fromhex(digits))


def _parse_exclude_color(value: str) -> ColorExclusion:
    if ":" in value:
        color_part, thresh_part = value.split(":", 1)
        threshold = float(thresh_part)
    else:
        color_part = value
        threshold = DEFAULT_EXCLUSION_THRESHOLD
    return ColorExclusion(_color(color_part), threshold)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--source", type=Path, help="Source photograph")
    inputs.add_argument("--palette", nargs="+", help="Raw hex swatches from a saved palette")
    parser.add_argument("--destination", type=Path, required=True, help="Output file path")
    parser.add_argument("--format", choices=FORMATS, help="Defaults to the destination extension (.json uses RGB)")
    parser.add_argument(
        "--theme-name",
        help="Defaults to the source filename stem (or 'theme'), with _light/_dark added for --bias",
    )
    parser.add_argument("--colors", type=int, choices=range(MIN_COLORS, MAX_COLORS + 1))
    parser.add_argument("--weights", nargs=3, type=float, default=(1, 1, 1),
                        metavar=("DOMINANT", "DISPARATE", "GRADIENT"))
    parser.add_argument("--bias", choices=[bias.value for bias in ThemeBias], default="off")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--exclude-background", action="store_true")
    parser.add_argument(
        "--exclude-color",
        action="append",
        default=[],
        metavar="RRGGBB[:THRESHOLD]",
        help="Exclude pixels within OKLab distance THRESHOLD (0..1) of hex color (repeatable)",
    )
    parser.add_argument("--lock", action="append", default=[], metavar="SLOT=RRGGBB",
                        help="Pin a raw color at a 1-based slot (repeatable)")
    parser.add_argument("--roles", nargs="+", help="Role names in swatch order")
    for field in ("warmth", "saturation", "lightness", "depth"):
        parser.add_argument("--" + field, type=float, default=0, help="Modifier in [-1, 1]")
    args = parser.parse_args(argv)
    try:
        count = args.colors or (len(args.palette) if args.palette else 4)
        if any(not math.isfinite(w) or w < 0 for w in args.weights) or args.seed < 0:
            raise ValueError("Weights and seed must be finite and nonnegative")
        config = ExtractionConfig(count, DistributionWeights(*args.weights), args.seed, ThemeBias(args.bias))
        values = (args.warmth, args.saturation, args.lightness, args.depth)
        if any(not -1 <= v <= 1 for v in values):
            raise ValueError("Modifiers must be between -1 and 1")
        if args.roles and sorted(args.roles) != sorted(active_roles_for_count(count)):
            raise ValueError("--roles must include each active role exactly once")
        if args.palette:
            if len(args.palette) != count or args.exclude_background or args.exclude_color or args.lock:
                raise ValueError("--palette requires matching color count and cannot use detection, exclusions, or locks")
            raw = [_color(value) for value in args.palette]
        else:
            if args.destination.exists() and args.source.samefile(args.destination):
                raise ValueError("Source and destination refer to the same file")
            exclusions = [_parse_exclude_color(item) for item in args.exclude_color]
            locks = {}
            for item in args.lock:
                slot, value = item.split("=", 1)
                index = int(slot) - 1
                if not 0 <= index < count or index in locks:
                    raise ValueError(f"Invalid or duplicate lock slot: {slot}")
                locks[index] = _color(value)
            with Image.open(args.source) as image:
                bg_mask = detect_foreground(image) if args.exclude_background else None
                color_mask = build_color_exclusion_mask(image, exclusions) if exclusions else None
                mask = combine_keep_masks(bg_mask, color_mask)
                raw = extract_palette(image, config, locks, keep_mask=mask).raw_colors
        colors = apply_modifiers(raw, ModifierConfig(*values))
        roles = args.roles or assign_theme_roles(colors, config.theme_bias).role_by_index
        if args.theme_name is not None:
            name = args.theme_name
        else:
            name = apply_bias_suffix(args.source.stem if args.source else "theme", ThemeBias(args.bias))
        fmt = args.format or {".css": "css", ".py": "python"}.get(args.destination.suffix.lower(), "json-rgb")
        output = export_palette(colors, FORMATS[fmt], roles, name)
        args.destination.write_text(output + "\n", encoding="utf-8")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
