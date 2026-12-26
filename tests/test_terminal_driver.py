"""The Terminal driver: 22 terminal slots filled from the image, across core, exports, recipes, CLI, and the window."""

import json
import math
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PIL import Image, ImageDraw
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication
from synthetic_data import make_synthetic_landscape, make_synthetic_sunset

from imagethemeextractor import cli
from imagethemeextractor.core.color_space import srgb_to_oklab, oklab_to_oklch, wcag_contrast_ratio
from imagethemeextractor.core.exporters import ExportFormat, export_palette
from imagethemeextractor.core.extractor import run_extraction
from imagethemeextractor.core.ghostty import ghostty_colors
from imagethemeextractor.core.kitty import kitty_colors
from imagethemeextractor.core.models import ExtractionConfig, ExtractionDriver, ModifierConfig, ThemeBias
from imagethemeextractor.core.presets import ThemePreset
from imagethemeextractor.core.recipes import Recipe, recipe_cli_args, render_recipe
from imagethemeextractor.core.theme_roles import TERMINAL_ROLES, is_terminal_roles
from imagethemeextractor.ui.main_window import MainWindow

TERMINAL = ExtractionDriver.TERMINAL


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    QStandardPaths.setTestModeEnabled(True)
    return QApplication.instance() or QApplication([])


@pytest.fixture
def image_path(tmp_path: Path) -> Path:
    path = tmp_path / "sunset.png"
    make_synthetic_sunset().save(path)
    return path


def _config(bias: ThemeBias = ThemeBias.DARK) -> ExtractionConfig:
    return ExtractionConfig(4, theme_bias=bias, driver=TERMINAL)


def test_terminal_driver_fills_22_named_slots() -> None:
    config = _config()
    assert config.palette_size == 22 and ExtractionConfig(5).palette_size == 5
    res = run_extraction(make_synthetic_landscape(), config)
    assert len(res.raw_colors) == 22 and res.roles == TERMINAL_ROLES
    assert is_terminal_roles(list(reversed(TERMINAL_ROLES))) and not is_terminal_roles(TERMINAL_ROLES[:16])
    by = dict(zip(res.roles, res.raw_colors))
    assert wcag_contrast_ratio(by["Foreground"], by["Background"]) >= 7
    for name in ("Red", "Green", "Yellow", "Blue", "Magenta", "Cyan"):
        assert wcag_contrast_ratio(by[name], by["Background"]) >= 4.5 - 0.05, name


def test_terminal_exports_use_the_slots_verbatim() -> None:
    res = run_extraction(make_synthetic_sunset(), _config())
    colors, roles = res.raw_colors, list(res.roles)
    term = ghostty_colors(colors, roles)
    assert term["palette"] == colors[2:18]
    assert (term["background"], term["foreground"], term["cursor-color"]) == (colors[0], colors[1], colors[18])
    assert kitty_colors(colors, roles)["selection_background"] == colors[20]
    data = json.loads(export_palette(colors, ExportFormat.JSON_HEX, roles, "t"))["t"]
    assert list(data)[:4] == ["background", "foreground", "black", "red"] and len(data) == 22
    assert f"color15                 #{bytes(colors[17]).hex()}" in export_palette(colors, ExportFormat.KITTY, roles)


def test_terminal_locks_pin_slots_and_refit_the_rest() -> None:
    scene = make_synthetic_landscape()
    base = run_extraction(scene, _config()).raw_colors
    pins = {0: (12, 16, 30), 3: (240, 40, 40), 18: (250, 200, 0)}  # background, red, cursor
    locked = run_extraction(scene, _config(), pins).raw_colors
    for idx, rgb in pins.items():
        assert locked[idx] == rgb
    assert locked[11] != base[11]  # bright red follows the locked red
    # The locked red never moves in the distinctness pass, so no other ANSI color sits on top of it.
    red = srgb_to_oklab(np.array(pins[3], dtype=np.uint8))
    for idx in (4, 5, 6, 7, 8):
        assert float(np.linalg.norm(srgb_to_oklab(np.array(locked[idx], dtype=np.uint8)) - red)) >= 0.05, idx


def test_cursor_prefers_a_vivid_subject_over_a_large_dull_area() -> None:
    img = Image.new("RGB", (200, 200), (150, 145, 138))  # big grey deck
    ImageDraw.Draw(img).ellipse([90, 90, 110, 110], fill=(235, 140, 20))  # small orange subject
    by = dict(zip(TERMINAL_ROLES, run_extraction(img, _config()).raw_colors))
    _, C, H = oklab_to_oklch(srgb_to_oklab(np.array(by["Cursor"], dtype=np.uint8)))
    assert C >= 0.08 and 40 <= math.degrees(H) % 360 <= 90


def test_terminal_recipe_preset_and_cli(tmp_path: Path, image_path: Path) -> None:
    recipe = Recipe(source=image_path, destination=tmp_path / "t.conf", driver=TERMINAL, theme_bias=ThemeBias.DARK, format="kitty")
    args = recipe_cli_args(recipe, str)
    assert args[args.index("--driver") + 1] == "terminal"
    rendered = render_recipe(recipe)
    assert rendered.startswith("# vim:ft=kitty") and "color15" in rendered
    assert Recipe.from_dict(recipe.to_dict()).driver is TERMINAL

    palette = tuple(run_extraction(image_path, _config()).raw_colors)
    saved = Recipe(palette=palette, destination=tmp_path / "t", driver=TERMINAL, format="ghostty")
    assert f"palette = 0=#{bytes(palette[2]).hex()}" in render_recipe(saved).splitlines()
    with pytest.raises(ValueError, match="22 are needed"):
        Recipe(palette=palette[:8], destination=tmp_path / "t", driver=TERMINAL)

    preset = ThemePreset(name="t", extraction=_config(), modifiers=ModifierConfig(),
                         colors=list(palette), role_by_index=list(TERMINAL_ROLES))
    assert ThemePreset.from_dict(preset.to_dict()).extraction.driver is TERMINAL

    out = tmp_path / "Sunset.conf"
    cli.main(["--source", str(image_path), "--driver", "terminal", "--bias", "dark", "--destination", str(out)])
    assert out.read_text().startswith("# vim:ft=kitty")
    hexes = [bytes(c).hex() for c in palette]
    out2 = tmp_path / "again.conf"
    cli.main(["--palette", *hexes, "--driver", "terminal", "--destination", str(out2)])
    assert f"background              #{hexes[0]}" in out2.read_text()


def test_window_terminal_driver(qapp: QApplication, tmp_path: Path, image_path: Path) -> None:
    win = MainWindow(preset_dir=tmp_path / "presets", settings_path=tmp_path / "settings.json")
    assert win.load_image(image_path)
    win.bias_buttons[ThemeBias.DARK].click()
    win.extract_button.click()
    assert win.scene_stack.currentWidget() is win.example_scene
    win.results_panel.cards[1].lock_button.click()  # a UI-role lock

    win.driver_buttons[TERMINAL].click()
    assert not win.color_count_spin.isEnabled() and not win.color_count_slider.isEnabled()
    win.extract_button.click()
    expected = run_extraction(win._pil_image, win.current_extraction_config())
    assert win._current_modified_colors == expected.raw_colors  # the UI-role lock was dropped
    assert win._locked_raw_colors == {}
    assert win.scene_stack.currentWidget() is win.terminal_preview
    assert win.terminal_preview.colors()["palette"] == expected.raw_colors[2:18]
    assert win.results_panel.current_roles == list(TERMINAL_ROLES)
    assert not win.results_panel.cards[0].role_combo.isEnabled()
    assert not win.results_panel.auto_roles_button.isEnabled()
    assert win.statusBar().currentMessage().startswith("Filled 22 slots")
    assert win.current_recipe().driver is TERMINAL

    # A terminal lock survives re-extraction with other weights.
    red = win._current_modified_colors[3]
    win.results_panel.cards[3].lock_button.click()
    win.bias_buttons[ThemeBias.LIGHT].click()
    win.extract_button.click()
    assert win._current_modified_colors[3] == red

    win.driver_buttons[ExtractionDriver.BALANCE].click()
    assert win.color_count_spin.isEnabled()
    win.extract_button.click()
    assert win.scene_stack.currentWidget() is win.example_scene
    assert len(win._current_modified_colors) == win.color_count_spin.value()
