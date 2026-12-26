"""Changing a setting that Extract depends on clears the preview until the next Extract."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication
from synthetic_data import make_synthetic_sunset

from imagethemeextractor.core.models import (
    DistributionWeights,
    ExtractionConfig,
    ExtractionDriver,
    ModifierConfig,
    ThemeBias,
)
from imagethemeextractor.core.presets import ThemePreset
from imagethemeextractor.core.extractor import run_extraction
from imagethemeextractor.core.theme_roles import TERMINAL_ROLES
from imagethemeextractor.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    QStandardPaths.setTestModeEnabled(True)
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp: QApplication, tmp_path: Path) -> MainWindow:
    path = tmp_path / "sunset.png"
    make_synthetic_sunset().save(path)
    w = MainWindow(preset_dir=tmp_path / "presets", settings_path=tmp_path / "settings.json")
    assert w.load_image(path)
    w.extract_button.click()
    return w


def _scene_cleared(w: MainWindow) -> bool:
    return w.example_scene._empty_label.isVisibleTo(w.example_scene) and "Settings changed" in w.example_scene._empty_label.text()


@pytest.mark.parametrize(
    "change,undo",
    [
        (lambda w: w.color_count_spin.setValue(7), lambda w: w.color_count_spin.setValue(4)),
        (lambda w: w.ternary_picker.set_weights(DistributionWeights(1, 0, 0), emit_signal=True),
         lambda w: w.ternary_picker.set_weights(DistributionWeights.BALANCED, emit_signal=True)),
        (lambda w: w.bias_buttons[ThemeBias.DARK].click(), lambda w: w.bias_buttons[ThemeBias.OFF].click()),
        (lambda w: w.driver_buttons[ExtractionDriver.SLOTS].click(),
         lambda w: w.driver_buttons[ExtractionDriver.BALANCE].click()),
        (lambda w: w.color_exclusions.add_exclusion((0, 0, 255), 0.1), lambda w: w.color_exclusions.clear()),
    ],
    ids=["count", "weights", "bias", "driver", "exclusions"],
)
def test_extraction_settings_clear_the_preview(win: MainWindow, change, undo) -> None:
    colors = list(win._current_modified_colors)
    assert not win.preview_is_stale() and not _scene_cleared(win)
    change(win)
    assert win.preview_is_stale() and _scene_cleared(win)
    assert win.results_panel.current_colors == colors  # swatches (and their locks) stay
    undo(win)  # back to the extracted settings: the preview returns
    assert not win.preview_is_stale() and not _scene_cleared(win)
    change(win)
    win.extract_button.click()
    assert not win.preview_is_stale() and not _scene_cleared(win)


def test_modifiers_and_roles_do_not_clear_the_preview(win: MainWindow) -> None:
    win.modifier_sliders["warmth"].setValue(20)
    win._on_role_change_requested(0, win._current_assignment.role_by_index[1])
    assert not win.preview_is_stale() and not _scene_cleared(win)


def test_terminal_preview_clears_too(win: MainWindow) -> None:
    win.driver_buttons[ExtractionDriver.TERMINAL].click()
    win.extract_button.click()
    assert win.terminal_preview.colors() is not None
    win.bias_buttons[ThemeBias.LIGHT].click()
    assert win.terminal_preview.colors() is None and "Settings changed" in win.terminal_preview._message


def test_saved_palettes_are_never_stale(qapp: QApplication, tmp_path: Path) -> None:
    palette = run_extraction(make_synthetic_sunset(), ExtractionConfig(4, driver=ExtractionDriver.TERMINAL)).raw_colors
    w = MainWindow(preset_dir=tmp_path / "presets", settings_path=tmp_path / "settings.json")
    preset = ThemePreset(name="term", extraction=ExtractionConfig(4, driver=ExtractionDriver.TERMINAL),
                         modifiers=ModifierConfig(), colors=list(palette), role_by_index=list(TERMINAL_ROLES))
    w.preset_store.save_preset(preset)
    assert w.apply_preset_by_name("term")
    assert w.results_panel.current_roles == list(TERMINAL_ROLES)  # a saved terminal palette keeps its slots
    w.bias_buttons[ThemeBias.DARK].click()
    assert not w.preview_is_stale() and w.terminal_preview.colors() is not None
