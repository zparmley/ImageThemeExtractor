"""Extract and export a theme without starting the desktop application."""

import argparse
import dataclasses
from pathlib import Path

from .core.models import (
    DEFAULT_EXCLUSION_THRESHOLD,
    MAX_COLORS,
    MIN_COLORS,
    ColorExclusion,
    DistributionWeights,
    ExtractionDriver,
    ModifierConfig,
    ThemeBias,
)
from .core.recipes import (
    FORMAT_KEYS,
    MODIFIER_FIELDS,
    Recipe,
    format_for_destination,
    load_recipe,
    parse_hex,
    render_recipe,
)

FORMATS = FORMAT_KEYS
_color = parse_hex


def _parse_exclude_color(value: str) -> ColorExclusion:
    if ":" in value:
        color_part, thresh_part = value.split(":", 1)
        threshold = float(thresh_part)
    else:
        color_part = value
        threshold = DEFAULT_EXCLUSION_THRESHOLD
    return ColorExclusion(_color(color_part), threshold)


def _parse_locks(items: list[str]) -> tuple[tuple[int, tuple[int, int, int]], ...]:
    locks: dict[int, tuple[int, int, int]] = {}
    for item in items:
        slot, value = item.split("=", 1)
        index = int(slot) - 1
        if index < 0 or index in locks:
            raise ValueError(f"Invalid or duplicate lock slot: {slot}")
        locks[index] = _color(value)
    return tuple(locks.items())


def _effective_format(args: argparse.Namespace, base: Recipe | None) -> str | None:
    """`--format` wins; a new `--destination` extension picks css/python/kitty/nvim/halloy; `.json` keeps a JSON variant."""
    if args.format is not None:
        return args.format
    recipe_format = base.format if base is not None else None
    if args.destination is None:
        return recipe_format
    by_extension = format_for_destination(args.destination)
    suffix = args.destination.suffix.lower()
    if suffix in (".css", ".py", ".conf", ".lua", ".toml"):
        return by_extension
    if suffix == ".json":
        return recipe_format if recipe_format in ("json-rgb", "json-hex") else "json-rgb"
    return recipe_format or by_extension


def _recipe_from_args(args: argparse.Namespace, base: Recipe | None) -> Recipe:
    """Apply explicitly passed flags on top of `base` (a loaded recipe), or on CLI defaults."""
    fields: dict = {}
    if base is not None:
        fields = {f.name: getattr(base, f.name) for f in dataclasses.fields(base)}
        fields["result_colors"] = None
        fields["created_at"] = None

    old_count = fields.get("num_colors", 4)
    if args.source is not None:
        fields["source"], fields["palette"] = args.source, None
    elif args.palette is not None:
        fields["source"], fields["palette"] = None, tuple(_color(value) for value in args.palette)
        if args.colors is None and len(args.palette) <= MAX_COLORS:  # 22 colors = a terminal palette
            fields["num_colors"] = len(args.palette)
        # Detection, exclusions, and locks only apply to images; drop the recipe's values.
        fields["exclude_background"], fields["exclude_colors"], fields["locks"] = False, (), ()
    if args.destination is not None:
        fields["destination"] = args.destination
    if args.colors is not None:
        fields["num_colors"] = args.colors
    new_count = fields.get("num_colors", 4)
    if base is not None and new_count != old_count:
        # Same as the GUI: a new color count drops custom roles and out-of-range locks.
        fields["roles"] = None
        fields["locks"] = tuple((i, rgb) for i, rgb in fields.get("locks", ()) if i < new_count)
    if args.weights is not None:
        fields["weights"] = DistributionWeights(*args.weights)
    if args.bias is not None:
        fields["theme_bias"] = ThemeBias(args.bias)
    if args.seed is not None:
        fields["seed"] = args.seed
    if args.driver is not None:
        fields["driver"] = ExtractionDriver(args.driver)
    if args.exclude_background is not None:
        fields["exclude_background"] = args.exclude_background
    if args.exclude_color is not None:
        fields["exclude_colors"] = tuple(_parse_exclude_color(item) for item in args.exclude_color)
    if args.lock is not None:
        fields["locks"] = _parse_locks(args.lock)
    if args.roles is not None:
        fields["roles"] = tuple(args.roles)
    if args.theme_name is not None:
        fields["theme_name"] = args.theme_name

    base_modifiers = fields.get("modifiers", ModifierConfig())
    values = {}
    for name in MODIFIER_FIELDS:
        value = getattr(args, name)
        values[name] = getattr(base_modifiers, name) if value is None else value
    if any(not -1 <= v <= 1 for v in values.values()):
        raise ValueError("Modifiers must be between -1 and 1")
    fields["modifiers"] = ModifierConfig(**values)
    fields["format"] = _effective_format(args, base)

    return Recipe(**fields)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipe", type=Path,
                        help="Recipe file to replay; any other flag passed overrides its value")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--source", type=Path, help="Source photograph")
    inputs.add_argument("--palette", nargs="+", help="Raw hex swatches from a saved palette")
    parser.add_argument("--destination", type=Path, help="Output file path (required without --recipe)")
    parser.add_argument("--format", choices=FORMATS, help="Defaults to the destination extension (.json uses RGB)")
    parser.add_argument(
        "--theme-name",
        help="Defaults to the source filename stem (or 'theme'), with _light/_dark added for --bias",
    )
    parser.add_argument("--colors", type=int, choices=range(MIN_COLORS, MAX_COLORS + 1))
    parser.add_argument("--weights", nargs=3, type=float, default=None,
                        metavar=("DOMINANT", "DISPARATE", "GRADIENT"), help="Defaults to 1 1 1")
    parser.add_argument("--bias", choices=[bias.value for bias in ThemeBias], help="Defaults to off")
    parser.add_argument("--seed", type=int, help="Defaults to 42")
    parser.add_argument(
        "--driver",
        choices=[d.value for d in ExtractionDriver],
        help="balance: pick colors for the image's balance, then assign roles (default). "
        "slots: fill each role directly from the image. "
        "terminal: fill the 22 terminal slots for Ghostty/Kitty themes (--colors is ignored)",
    )
    parser.add_argument("--exclude-background", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument(
        "--exclude-color",
        action="append",
        default=None,
        metavar="RRGGBB[:THRESHOLD]",
        help="Exclude pixels within OKLab distance THRESHOLD (0..1) of hex color (repeatable)",
    )
    parser.add_argument("--lock", action="append", default=None, metavar="SLOT=RRGGBB",
                        help="Pin a raw color at a 1-based slot (repeatable)")
    parser.add_argument("--roles", nargs="+", help="Role names in swatch order")
    for name in MODIFIER_FIELDS:
        parser.add_argument("--" + name, type=float, default=None, help="Modifier in [-1, 1] (default 0)")
    args = parser.parse_args(argv)
    if args.recipe is None:
        if args.source is None and args.palette is None:
            parser.error("one of the arguments --source --palette --recipe is required")
        if args.destination is None:
            parser.error("the following arguments are required: --destination (or --recipe)")
    try:
        base = load_recipe(args.recipe) if args.recipe is not None else None
        recipe = _recipe_from_args(args, base)
        if recipe.source is not None and recipe.destination.exists() and recipe.source.samefile(recipe.destination):
            raise ValueError("Source and destination refer to the same file")
        output = render_recipe(recipe)
        recipe.destination.write_text(output + "\n", encoding="utf-8")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
