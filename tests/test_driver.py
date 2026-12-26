"""The extraction driver (Balance | Slots) across core, recipes, CLI, presets, and the window."""

import json
import os
import shlex
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication
from synthetic_data import make_synthetic_landscape, make_synthetic_sunset

from imagethemeextractor import cli
from imagethemeextractor.core.exporters import role_to_key
from imagethemeextractor.core.extractor import extract_palette, run_extraction
from imagethemeextractor.core.color_space import rgb_to_hex
from imagethemeextractor.core.models import (
    DistributionWeights,
    ExtractionConfig,
    ExtractionDriver,
    ModifierConfig,
    ThemeBias,
)
from imagethemeextractor.core.presets import ThemePreset
from imagethemeextractor.core.recipes import Recipe, load_recipe, recipe_cli_args, render_recipe, save_recipe
from imagethemeextractor.core.theme_roles import active_roles_for_count
from imagethemeextractor.ui.main_window import MainWindow

SLOTS = ExtractionDriver.SLOTS


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    QStandardPaths.setTestModeEnabled(True)
    return QApplication.instance() or QApplication([])


@pytest.fixture
def image_path(tmp_path: Path) -> Path:
    path = tmp_path / "sunset.png"
    make_synthetic_sunset().save(path)
    return path


def test_run_extraction_dispatches_on_driver() -> None:
    img = make_synthetic_landscape()
    balance = ExtractionConfig(6, theme_bias=ThemeBias.LIGHT)
    assert run_extraction(img, balance).raw_colors == extract_palette(img, balance).raw_colors
    assert run_extraction(img, balance).roles is None

    slots = run_extraction(img, ExtractionConfig(6, theme_bias=ThemeBias.LIGHT, driver=SLOTS))
    assert list(slots.roles) == list(active_roles_for_count(6))
    assert len(set(slots.raw_colors)) == 6
    assert ExtractionConfig(4, driver="slots").driver is SLOTS  # strings coerce like ThemeBias


def test_slot_locks_pin_the_role_and_refit_the_rest() -> None:
    img = make_synthetic_landscape()
    config = ExtractionConfig(8, theme_bias=ThemeBias.DARK, driver=SLOTS)
    free = run_extraction(img, config)
    pinned = (200, 40, 160)
    locked = run_extraction(img, config, {2: pinned})  # index 2 is Accent
    assert locked.roles[2] == "Accent" and locked.raw_colors[2] == pinned
    assert locked.raw_colors[0] == free.raw_colors[0]  # Background comes before Accent
    assert pinned not in locked.raw_colors[3:]


def test_recipe_round_trip_cli_args_and_render(tmp_path: Path, image_path: Path) -> None:
    recipe = Recipe(destination=tmp_path / "t.json", source=image_path, num_colors=6,
                    theme_bias=ThemeBias.DARK, driver=SLOTS, format="json-hex", theme_name="t")
    path = save_recipe(recipe, tmp_path / "t.recipe.json")
    assert json.loads(path.read_text())["driver"] == "slots"
    assert load_recipe(path).driver is SLOTS

    data = recipe.to_dict()
    del data["driver"]
    assert Recipe.from_dict(data).driver is ExtractionDriver.BALANCE  # older recipes
    data["driver"] = "auto"
    with pytest.raises(ValueError, match="driver"):
        Recipe.from_dict(data)

    args = recipe_cli_args(recipe, str)
    assert args[args.index("--driver") + 1] == "slots"
    assert "--driver" not in recipe_cli_args(Recipe(destination=tmp_path / "b.json", source=image_path), str)

    # Slot roles are used as-is: each exported key holds the color filled for that role.
    expected = run_extraction(image_path, recipe.extraction_config)
    out = json.loads(render_recipe(recipe))["t"]
    assert out == {role_to_key(r): rgb_to_hex(c) for r, c in zip(expected.roles, expected.raw_colors)}


def test_cli_driver_flag(tmp_path: Path, image_path: Path) -> None:
    slots_out, balance_out = tmp_path / "s.json", tmp_path / "b.json"
    common = ["--source", str(image_path), "--colors", "6", "--bias", "light", "--format", "json-hex"]
    cli.main([*common, "--driver", "slots", "--destination", str(slots_out)])
    cli.main([*common, "--destination", str(balance_out)])
    assert slots_out.read_text() != balance_out.read_text()
    recipe = Recipe(destination=slots_out, source=image_path, num_colors=6, theme_bias=ThemeBias.LIGHT,
                    driver=SLOTS, format="json-hex")
    assert slots_out.read_text() == render_recipe(recipe) + "\n"


def test_preset_round_trip_keeps_driver() -> None:
    preset = ThemePreset(name="p", extraction=ExtractionConfig(5, driver=SLOTS), modifiers=ModifierConfig())
    data = preset.to_dict()
    assert data["extraction"]["driver"] == "slots"
    assert ThemePreset.from_dict(data).extraction.driver is SLOTS
    del data["extraction"]["driver"]
    assert ThemePreset.from_dict(data).extraction.driver is ExtractionDriver.BALANCE


def test_window_driver_control(qapp: QApplication, tmp_path: Path, image_path: Path) -> None:
    win = MainWindow(preset_dir=tmp_path / "presets", settings_path=tmp_path / "settings.json")
    assert win.current_driver() is ExtractionDriver.BALANCE
    assert win.load_image(image_path)
    win.color_count_spin.setValue(8)
    win.bias_buttons[ThemeBias.DARK].click()
    win.extract_button.click()
    balance_colors = list(win._current_modified_colors)

    # Choosing Slots changes nothing until Extract; it only says so.
    win.driver_buttons[SLOTS].click()
    assert win._raw_result.config.driver is ExtractionDriver.BALANCE
    assert "Click Extract" in win.statusBar().currentMessage()

    win.extract_button.click()
    expected = run_extraction(win._pil_image, win.current_extraction_config())
    assert win._raw_result.roles == expected.roles
    assert win._current_modified_colors == expected.raw_colors
    assert win._current_assignment.role_by_index == list(active_roles_for_count(8))
    assert win.statusBar().currentMessage().startswith("Filled 8 slots")
    assert balance_colors != expected.raw_colors

    # A lock pins that role across re-extraction; Auto roles restores the slot roles after a swap.
    accent = win._current_modified_colors[2]
    win.results_panel.cards[2].lock_button.click()
    win.ternary_picker.set_weights(DistributionWeights(0, 1, 0), emit_signal=False)
    win.extract_button.click()
    assert win._current_modified_colors[2] == accent
    win._on_role_change_requested(2, "Surface")
    assert win._current_assignment.role_by_index[2] == "Surface"
    win._on_auto_roles_requested()
    assert win._current_assignment.role_by_index == list(active_roles_for_count(8))

    # A bias change keeps slot roles but asks for a re-extract.
    win.bias_buttons[ThemeBias.LIGHT].click()
    assert win._current_assignment.role_by_index == list(active_roles_for_count(8))
    assert "refill the slots" in win.statusBar().currentMessage()

    # The recipe, CLI command, and presets carry the driver; Reset returns to Balance.
    assert win.current_recipe().driver is SLOTS
    assert "--driver" in shlex.split(win.cli_command())
    win.save_preset_by_name("slots preset")
    win.reset_settings()
    assert win.current_driver() is ExtractionDriver.BALANCE
    win.apply_preset_by_name("slots preset")
    assert win.current_driver() is SLOTS
    win.close()
