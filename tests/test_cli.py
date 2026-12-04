"""CLI default theme name follows --bias; an explicit --theme-name is kept."""

import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from imagethemeextractor import cli

PALETTE = ["dc2828", "28b43c", "235fdc", "101010"]


def _theme_name(path: Path) -> str:
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert len(payload) == 1
    return next(iter(payload))


@pytest.mark.parametrize(("bias", "expected"), [("off", "theme"), ("light", "theme_light"), ("dark", "theme_dark")])
def test_palette_default_name_follows_bias(tmp_path: Path, bias: str, expected: str) -> None:
    dest = tmp_path / "out.json"
    cli.main(["--palette", *PALETTE, "--bias", bias, "--destination", str(dest)])
    assert _theme_name(dest) == expected


def test_source_default_name_gets_dark_suffix(tmp_path: Path) -> None:
    src = tmp_path / "sunset.png"
    image = Image.new("RGB", (32, 32), (20, 20, 30))
    ImageDraw.Draw(image).rectangle((0, 0, 15, 31), fill=(230, 180, 60))
    image.save(src)
    dest = tmp_path / "out.json"
    cli.main(["--source", str(src), "--colors", "2", "--bias", "dark", "--destination", str(dest)])
    assert _theme_name(dest) == "sunset_dark"


@pytest.mark.parametrize("given", ["foo", "foo_light"])
def test_explicit_theme_name_is_used_as_given(tmp_path: Path, given: str) -> None:
    dest = tmp_path / "out.json"
    cli.main(["--palette", *PALETTE, "--bias", "dark", "--theme-name", given, "--destination", str(dest)])
    assert _theme_name(dest) == given
