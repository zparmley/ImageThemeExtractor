"""CLI --recipe replay and flag overrides."""

import dataclasses
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from imagethemeextractor import cli
from imagethemeextractor.core.models import ColorExclusion, DistributionWeights, ModifierConfig, ThemeBias
from imagethemeextractor.core.recipes import Recipe, load_recipe, render_recipe, save_recipe


def _make_image(path: Path) -> Path:
    image = Image.new("RGB", (64, 48), (30, 34, 40))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 20, 47), fill=(220, 40, 40))
    draw.rectangle((21, 0, 34, 47), fill=(40, 180, 60))
    draw.rectangle((35, 0, 44, 23), fill=(35, 95, 220))
    draw.rectangle((35, 24, 44, 47), fill=(240, 230, 200))
    draw.rectangle((45, 0, 54, 47), fill=(150, 120, 90))
    draw.rectangle((55, 0, 63, 47), fill=(90, 60, 140))
    image.save(path)
    return path


@pytest.fixture
def image_recipe(tmp_path: Path) -> tuple[Path, Recipe]:
    photos = tmp_path / "photos"
    photos.mkdir()
    source = _make_image(photos / "blocks.png")
    recipe = Recipe(
        destination=tmp_path / "themes" / "blocks_dark.json",
        source=source,
        num_colors=6,
        seed=3,
        theme_bias=ThemeBias.DARK,
        weights=DistributionWeights(0.5, 0.3, 0.2),
        exclude_colors=(ColorExclusion((150, 120, 90), 0.05),),
        locks=((0, (30, 34, 40)),),
        modifiers=ModifierConfig(warmth=0.2, lightness=-0.1),
        roles=("Background", "Text", "Surface", "Accent", "Accent 2", "Muted"),
        theme_name="blocks_dark",
        format="json-hex",
    )
    (tmp_path / "themes").mkdir()
    (tmp_path / "recipes").mkdir()
    return save_recipe(recipe, tmp_path / "recipes" / "blocks.recipe.json"), recipe


def test_recipe_alone_writes_destination_in_recipe_format(
    image_recipe, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, recipe = image_recipe
    monkeypatch.chdir(tmp_path / "photos")  # paths resolve against the recipe's folder, not the CWD
    cli.main(["--recipe", str(path)])
    written = recipe.destination.read_text(encoding="utf-8")
    assert written == render_recipe(recipe) + "\n"
    payload = json.loads(written)
    assert list(payload) == ["blocks_dark"]
    inner = payload["blocks_dark"]
    assert len(inner) == 6 and all(isinstance(v, str) and v.startswith("#") for v in inner.values())
    assert inner["background"] == "#" + "".join(f"{c:02X}" for c in render_colors_for_slot0(recipe))


def render_colors_for_slot0(recipe: Recipe) -> tuple[int, int, int]:
    from imagethemeextractor.core.modifiers import apply_modifiers

    # Slot 1 is locked to the backdrop color and assigned Background; modifiers still apply.
    return apply_modifiers([recipe.locks[0][1]], recipe.modifiers)[0]


def test_colors_and_destination_override_keep_everything_else(image_recipe, tmp_path: Path) -> None:
    path, recipe = image_recipe
    other = tmp_path / "other.css"
    cli.main(["--recipe", str(path), "--colors", "8", "--destination", str(other)])
    assert not recipe.destination.exists()
    css = other.read_text(encoding="utf-8")
    assert css.startswith("/* blocks_dark */")
    assert css.count("--color-") == 8
    expected = dataclasses.replace(recipe, num_colors=8, roles=None, destination=other, format="css")
    assert css == render_recipe(expected) + "\n"


@pytest.mark.parametrize(
    ("dest_name", "expected_format"),
    [("x.css", "css"), ("x.py", "python"), ("x.json", "json-hex"), ("x.txt", "json-hex")],
)
def test_destination_override_format_rule(image_recipe, tmp_path: Path, dest_name: str, expected_format: str) -> None:
    path, recipe = image_recipe
    dest = tmp_path / dest_name
    cli.main(["--recipe", str(path), "--destination", str(dest)])
    expected = dataclasses.replace(recipe, destination=dest, format=expected_format)
    assert dest.read_text(encoding="utf-8") == render_recipe(expected) + "\n"


def test_explicit_format_wins(image_recipe, tmp_path: Path) -> None:
    path, recipe = image_recipe
    dest = tmp_path / "x.css"
    cli.main(["--recipe", str(path), "--destination", str(dest), "--format", "json-rgb"])
    assert list(json.loads(dest.read_text(encoding="utf-8"))) == ["blocks_dark"]


def test_flag_overrides(image_recipe, tmp_path: Path) -> None:
    path, recipe = image_recipe
    dest = tmp_path / "o.json"
    cli.main(["--recipe", str(path), "--destination", str(dest), "--theme-name", "foo", "--warmth", "0",
              "--bias", "light", "--seed", "9", "--weights", "1", "0", "0"])
    expected = dataclasses.replace(
        recipe, destination=dest, theme_name="foo", theme_bias=ThemeBias.LIGHT, seed=9,
        weights=DistributionWeights(1.0, 0.0, 0.0), modifiers=ModifierConfig(warmth=0.0, lightness=-0.1),
    )
    assert dest.read_text(encoding="utf-8") == render_recipe(expected) + "\n"

    # The blocks image has no distinct subject, so only a recipe with detection turned off can run.
    on = dataclasses.replace(recipe, exclude_background=True)
    on_path = save_recipe(on, tmp_path / "recipes" / "on.recipe.json")
    with pytest.raises(SystemExit):
        cli.main(["--recipe", str(on_path), "--destination", str(tmp_path / "fails.json")])
    off_dest = tmp_path / "off.json"
    cli.main(["--recipe", str(on_path), "--no-exclude-background", "--destination", str(off_dest)])
    expected_off = dataclasses.replace(recipe, destination=off_dest)
    assert off_dest.read_text(encoding="utf-8") == render_recipe(expected_off) + "\n"


def test_exclusion_and_lock_flags_replace_recipe_lists(image_recipe, tmp_path: Path) -> None:
    path, recipe = image_recipe
    dest = tmp_path / "o.json"
    cli.main(["--recipe", str(path), "--destination", str(dest), "--exclude-color", "dc2828:0.05",
              "--lock", "2=f0e6c8"])
    expected = dataclasses.replace(
        recipe, destination=dest, exclude_colors=(ColorExclusion((220, 40, 40), 0.05),),
        locks=((1, (240, 230, 200)),),
    )
    assert dest.read_text(encoding="utf-8") == render_recipe(expected) + "\n"


def test_palette_recipe(tmp_path: Path) -> None:
    recipe = Recipe(
        destination=tmp_path / "pal.json",
        palette=((35, 39, 44), (213, 220, 230), (74, 111, 55), (39, 68, 39)),
        num_colors=4,
        theme_bias=ThemeBias.DARK,
        theme_name="pal",
        format="json-hex",
    )
    path = save_recipe(recipe, tmp_path / "pal.recipe.json")
    cli.main(["--recipe", str(path)])
    payload = json.loads(recipe.destination.read_text(encoding="utf-8"))
    assert set(payload["pal"].values()) == {"#23272C", "#D5DCE6", "#4A6F37", "#274427"}

    # A palette recipe cannot change its color count.
    with pytest.raises(SystemExit):
        cli.main(["--recipe", str(path), "--colors", "6"])

    # An explicit --palette replaces the recipe's palette.
    dest = tmp_path / "pal2.json"
    cli.main(["--recipe", str(path), "--palette", "000000", "ffffff", "--destination", str(dest)])
    assert set(json.loads(dest.read_text(encoding="utf-8"))["pal"].values()) == {"#000000", "#FFFFFF"}


def test_source_and_palette_flags_replace_each_other(image_recipe, tmp_path: Path) -> None:
    path, recipe = image_recipe
    dest = tmp_path / "from_palette.json"
    cli.main(["--recipe", str(path), "--palette", "000000", "ffffff", "--destination", str(dest)])
    # Image-only settings and the 6-color roles are dropped; name, bias, modifiers, format are kept.
    expected = dataclasses.replace(
        recipe, source=None, palette=((0, 0, 0), (255, 255, 255)), num_colors=2, exclude_colors=(),
        locks=(), roles=None, destination=dest,
    )
    assert dest.read_text(encoding="utf-8") == render_recipe(expected) + "\n"
    assert len(json.loads(dest.read_text(encoding="utf-8"))["blocks_dark"]) == 2

    # A roles or lock flag that does not fit the new palette is still an error.
    with pytest.raises(SystemExit):
        cli.main(["--recipe", str(path), "--palette", "000000", "ffffff", "--lock", "1=000000",
                  "--destination", str(dest)])

    pal = Recipe(destination=tmp_path / "p.json", palette=((0, 0, 0), (255, 255, 255)), num_colors=2)
    pal_path = save_recipe(pal, tmp_path / "p.recipe.json")
    dest2 = tmp_path / "from_source.json"
    cli.main(["--recipe", str(pal_path), "--source", str(recipe.source), "--destination", str(dest2)])
    assert list(json.loads(dest2.read_text(encoding="utf-8"))) == ["blocks"]


def test_future_schema_version_exits(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    path = tmp_path / "future.recipe.json"
    path.write_text(json.dumps({"kind": "imagethemeextractor.recipe", "schema_version": 2,
                                "palette": ["000000", "ffffff"], "destination": "x.json"}), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        cli.main(["--recipe", str(path)])
    assert exc.value.code == 1
    assert "newer" in capsys.readouterr().err


def test_without_recipe_source_and_destination_are_still_required(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--destination", str(tmp_path / "x.json")])
    with pytest.raises(SystemExit):
        cli.main(["--palette", "000000", "ffffff"])


def test_loaded_recipe_matches_saved(image_recipe) -> None:
    path, recipe = image_recipe
    assert load_recipe(path) == recipe
