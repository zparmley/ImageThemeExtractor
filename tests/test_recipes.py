"""Recipe model: round trips, validation, and path handling."""

import json
import math
from pathlib import Path

import pytest

from imagethemeextractor.core.models import ColorExclusion, DistributionWeights, ModifierConfig, ThemeBias
from imagethemeextractor.core.recipes import (
    RECIPE_KIND,
    Recipe,
    default_recipe_filename,
    load_recipe,
    save_recipe,
)


def _full_recipe(base: Path) -> Recipe:
    return Recipe(
        destination=base / "out" / "alpine_dark.css",
        source=base / "photos" / "alpine.png",
        num_colors=6,
        seed=7,
        theme_bias=ThemeBias.DARK,
        weights=DistributionWeights(0.5, 0.3, 0.2),
        exclude_background=True,
        exclude_colors=(ColorExclusion((220, 40, 40), 0.08), ColorExclusion((1, 2, 3), 0.1)),
        locks=((0, (35, 39, 44)), (3, (200, 10, 10))),
        modifiers=ModifierConfig(0.2, 0.0, -0.1, 0.35),
        roles=("Text", "Background", "Accent", "Surface", "Accent 2", "Muted"),
        theme_name="alpine_dark",
        format="css",
        result_colors=(("Text", "#D5DCE6"), ("Background", "#23272C")),
        created_at="2026-12-04T22:15:00+00:00",
    )


def _palette_recipe(base: Path) -> Recipe:
    return Recipe(
        destination=base / "pal.json",
        palette=((35, 39, 44), (213, 220, 230), (74, 111, 55)),
        num_colors=3,
        theme_bias=ThemeBias.LIGHT,
    )


def _minimal(**overrides) -> dict:
    data = {"kind": RECIPE_KIND, "schema_version": 1, "source": "a.png", "destination": "a.json"}
    data.update(overrides)
    return data


@pytest.mark.parametrize("factory", [_full_recipe, _palette_recipe])
def test_round_trip(tmp_path: Path, factory) -> None:
    recipe = factory(tmp_path)
    for base_dir in (None, tmp_path, tmp_path / "recipes"):
        assert Recipe.from_dict(recipe.to_dict(base_dir=base_dir), base_dir=base_dir) == recipe
    # Survives JSON serialization too.
    text = json.dumps(recipe.to_dict(base_dir=tmp_path))
    assert Recipe.from_dict(json.loads(text), base_dir=tmp_path) == recipe


def test_to_dict_shape(tmp_path: Path) -> None:
    data = _full_recipe(tmp_path).to_dict(base_dir=tmp_path / "recipes")
    assert list(data)[:3] == ["kind", "schema_version", "source"]
    assert data["kind"] == RECIPE_KIND and data["schema_version"] == 1
    assert data["source"] == "../photos/alpine.png"
    assert data["destination"] == "../out/alpine_dark.css"
    assert data["locks"] == {"1": "#23272C", "4": "#C80A0A"}
    assert data["exclude_colors"][0] == {"color": "#DC2828", "threshold": 0.08}
    assert data["weights"] == {"dominant": 0.5, "disparate": 0.3, "gradient": 0.2}
    assert data["result"] == {
        "created_at": "2026-12-04T22:15:00+00:00",
        "colors": {"Text": "#D5DCE6", "Background": "#23272C"},
    }
    palette = _palette_recipe(tmp_path).to_dict()
    assert palette["palette"] == ["#23272C", "#D5DCE6", "#4A6F37"] and "source" not in palette


def test_missing_optional_keys_use_cli_defaults(tmp_path: Path) -> None:
    recipe = Recipe.from_dict(_minimal(), base_dir=tmp_path)
    assert recipe.num_colors == 4 and recipe.seed == 42
    assert recipe.theme_bias is ThemeBias.OFF
    assert recipe.weights == DistributionWeights(1.0, 1.0, 1.0)
    assert not recipe.exclude_background and recipe.exclude_colors == () and recipe.locks == ()
    assert recipe.modifiers == ModifierConfig()
    assert recipe.roles is None and recipe.theme_name is None
    assert recipe.effective_theme_name() == "a"
    assert recipe.effective_format() == "json-rgb"
    palette = Recipe.from_dict(_minimal(source=None, palette=["111111", "#eeeeee"]))
    assert palette.num_colors == 2 and palette.effective_theme_name() == "theme"


def test_unknown_keys_are_ignored(tmp_path: Path) -> None:
    data = _minimal(future="x", weights={"dominant": 2, "disparate": 1, "gradient": 1, "extra": 9},
                    result={"colors": {"Background": "#000000"}, "note": "hi"})
    recipe = Recipe.from_dict(data, base_dir=tmp_path)
    assert recipe.weights == DistributionWeights(2.0, 1.0, 1.0)


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"kind": "other"}, "Not an ImageThemeExtractor recipe"),
        ({"schema_version": 2}, "newer than this version"),
        ({"schema_version": "1"}, "schema_version"),
        ({"source": None, "palette": ["#12345", "eeeeee"]}, "six-digit hex"),
        ({"source": None, "palette": ["zzzzzz", "eeeeee"]}, "six-digit hex"),
        ({"palette": ["111111", "eeeeee"]}, "exactly one of"),
        ({"source": None}, "exactly one of"),
        ({"destination": None}, "destination"),
        ({"locks": {"0": "111111"}}, "out of range"),
        ({"locks": {"5": "111111"}}, "out of range"),
        ({"locks": {"x": "111111"}}, "Invalid lock slot"),
        ({"locks": {"1": "111111", "01": "222222"}}, "Duplicate lock slot"),
        ({"locks": {"1": "#11"}}, "six-digit hex"),
        ({"roles": ["Background", "Text", "Accent", "Accent"]}, "roles must include"),
        ({"roles": ["Background", "Text"]}, "roles must include"),
        ({"weights": {"dominant": -1}}, "finite and nonnegative"),
        ({"weights": {"dominant": math.nan}}, "finite and nonnegative"),
        ({"weights": {"dominant": "a"}}, "must be a number"),
        ({"modifiers": {"warmth": 1.5}}, "between -1 and 1"),
        ({"exclude_colors": [{"color": "dc2828", "threshold": 1.5}]}, "threshold"),
        ({"exclude_colors": [{"color": "nope"}]}, "six-digit hex"),
        ({"exclude_background": "yes"}, "true or false"),
        ({"num_colors": 17}, "num_colors"),
        ({"seed": -1}, "seed"),
        ({"theme_bias": "dim"}, "theme_bias"),
        ({"format": "yaml"}, "Unknown format"),
        ({"source": None, "palette": ["111111", "eeeeee"], "num_colors": 3}, "Palette has 2 colors"),
        ({"source": None, "palette": ["111111", "eeeeee"], "locks": {"1": "111111"}}, "palette cannot"),
    ],
)
def test_validation_errors(tmp_path: Path, overrides: dict, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        Recipe.from_dict(_minimal(**overrides), base_dir=tmp_path)


def test_non_object_recipe_is_rejected() -> None:
    with pytest.raises(ValueError, match="JSON object"):
        Recipe.from_dict(["not", "a", "recipe"])


def test_invalid_json_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.recipe.json"
    path.write_text("{ nope", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_recipe(path)


def test_save_writes_relative_posix_paths_and_load_resolves_from_recipe_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recipe = _full_recipe(tmp_path)
    (tmp_path / "recipes").mkdir()
    recipe_path = save_recipe(recipe, tmp_path / "recipes" / "alpine.recipe.json")
    data = json.loads(recipe_path.read_text(encoding="utf-8"))
    assert data["source"] == "../photos/alpine.png"
    assert data["destination"] == "../out/alpine_dark.css"
    assert recipe_path.read_text(encoding="utf-8").endswith("}\n")

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    loaded = load_recipe(recipe_path)
    assert loaded == recipe
    assert loaded.source == tmp_path / "photos" / "alpine.png"


def test_relative_load_path_resolves_against_recipe_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "r").mkdir()
    (tmp_path / "r" / "x.recipe.json").write_text(json.dumps(_minimal(source="img/a.png")), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    loaded = load_recipe("r/x.recipe.json")
    assert loaded.source == tmp_path / "r" / "img" / "a.png"
    assert loaded.destination == tmp_path / "r" / "a.json"


def test_home_is_expanded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    recipe = Recipe.from_dict(_minimal(source="~/pics/a.png"), base_dir=tmp_path / "other")
    assert recipe.source == tmp_path / "pics" / "a.png"


def test_absolute_path_when_no_relative_path_is_possible(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def raising(*_args, **_kwargs):
        raise ValueError("path is on mount 'D:', start on mount 'C:'")

    monkeypatch.setattr("imagethemeextractor.core.recipes.os.path.relpath", raising)
    recipe = _full_recipe(tmp_path)
    data = recipe.to_dict(base_dir=tmp_path / "recipes")
    assert data["source"] == (tmp_path / "photos" / "alpine.png").as_posix()
    assert Path(data["destination"]).is_absolute()
    assert Recipe.from_dict(data, base_dir=tmp_path / "recipes") == recipe


@pytest.mark.parametrize(
    ("name", "expected"),
    [("alpine_dark", "alpine_dark.recipe.json"), ("a/b: c", "a_b_ c.recipe.json"), ("", "theme.recipe.json"),
     ("  ..  ", "theme.recipe.json")],
)
def test_default_recipe_filename(name: str, expected: str) -> None:
    assert default_recipe_filename(name) == expected


def test_default_theme_name_gets_bias_suffix_but_stored_name_is_exact(tmp_path: Path) -> None:
    dark = Recipe.from_dict(_minimal(theme_bias="dark"), base_dir=tmp_path)
    assert dark.effective_theme_name() == "a_dark"
    palette = Recipe.from_dict(_minimal(source=None, palette=["111111", "eeeeee"], theme_bias="light"))
    assert palette.effective_theme_name() == "theme_light"
    stored = Recipe.from_dict(_minimal(theme_bias="dark", theme_name="plain"), base_dir=tmp_path)
    assert stored.effective_theme_name() == "plain"
