"""Headless PySide6 UI smoke tests using QT_QPA_PLATFORM=offscreen."""

import ast
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFileDialog
from synthetic_data import make_synthetic_landscape

from imagethemeextractor.core.color_space import relative_luminance
from imagethemeextractor.core.exporters import ExportFormat, export_palette, role_to_key
from imagethemeextractor.core.models import MAX_COLORS, MIN_COLORS, DistributionWeights, ThemeBias
from imagethemeextractor.core.recent_dirs import EXPORT_DIR
from imagethemeextractor.core.theme_roles import ROLE_ORDER, assign_theme_roles
from imagethemeextractor.ui.main_window import MainWindow
from imagethemeextractor.ui.widgets.ternary_picker import (
    barycentric_to_xy,
    xy_to_barycentric_clamped,
)


@pytest.fixture
def sample_image_path(tmp_path: Path) -> Path:
    path = tmp_path / "alpine_kayak.png"
    make_synthetic_landscape().save(path)
    return path


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    # Keep QStandardPaths (e.g. Pictures for the Open dialog) away from real user folders.
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_ternary_barycentric_roundtrip_and_clamping() -> None:
    v_top = (100.0, 20.0)
    v_left = (20.0, 160.0)
    v_right = (180.0, 160.0)

    # Corners
    assert xy_to_barycentric_clamped(*v_top, v_top, v_left, v_right) == DistributionWeights(1.0, 0.0, 0.0)
    assert xy_to_barycentric_clamped(*v_left, v_top, v_left, v_right) == DistributionWeights(0.0, 0.0, 1.0)
    assert xy_to_barycentric_clamped(*v_right, v_top, v_left, v_right) == DistributionWeights(0.0, 1.0, 0.0)

    # Centroid
    cx, cy = barycentric_to_xy(1 / 3, 1 / 3, 1 / 3, v_top, v_left, v_right)
    centroid_w = xy_to_barycentric_clamped(cx, cy, v_top, v_left, v_right)
    assert abs(centroid_w.dominant - 1 / 3) < 1e-6
    assert abs(centroid_w.disparate - 1 / 3) < 1e-6
    assert abs(centroid_w.gradient - 1 / 3) < 1e-6

    # Outside point clamps cleanly to non-negative weights summing to 1.0
    clamped = xy_to_barycentric_clamped(100.0, -50.0, v_top, v_left, v_right)
    assert abs(clamped.dominant - 1.0) < 1e-6
    assert clamped.disparate >= 0.0 and clamped.gradient >= 0.0


def test_main_window_end_to_end_flow(
    qapp: QApplication,
    tmp_path: Path,
    sample_image_path: Path,
) -> None:
    window = MainWindow(preset_dir=tmp_path)
    assert not window.extract_button.isEnabled()

    assert window.load_image(sample_image_path)
    assert window.image_view.has_image()
    assert window.extract_button.isEnabled()
    assert window.results_panel.theme_name_edit.text() == "alpine_kayak"

    window.color_count_spin.setValue(4)
    window.extract_button.click()
    qapp.processEvents()

    assert len(window.results_panel.cards) == 4
    assert window.example_scene.active_color_count == 4
    initial_colors = window.results_panel.current_colors

    # Moving modifier sliders updates palette live
    window.modifier_sliders["warmth"].setValue(60)
    window.modifier_sliders["saturation"].setValue(30)
    window.modifier_sliders["lightness"].setValue(25)
    window.modifier_sliders["depth"].setValue(40)
    qapp.processEvents()

    modified_colors = window.results_panel.current_colors
    assert len(modified_colors) == 4
    assert modified_colors != initial_colors

    # Verify ExampleScene scales cleanly across 2..16 colors
    sample_16 = [
        (245, 246, 248),
        (22, 28, 36),
        (46, 108, 220),
        (232, 236, 242),
        (230, 120, 45),
        (102, 112, 128),
        (185, 194, 206),
        (250, 204, 21),
        (155, 58, 208),
        (238, 240, 245),
        (212, 216, 224),
        (12, 15, 20),
        (20, 175, 145),
        (224, 229, 238),
        (132, 142, 158),
        (160, 170, 185),
    ]
    for k in range(MIN_COLORS, MAX_COLORS + 1):
        sub = sample_16[:k]
        window.example_scene.set_palette(sub, assign_theme_roles(sub))
        assert window.example_scene.active_color_count == k
        assert (not window.example_scene._accent3_chip.isHidden()) == (k >= 9)
        assert (not window.example_scene._inner_panel.isHidden()) == (k >= 10)
        assert (not window.example_scene._action_divider.isHidden()) == (k >= 11)
        assert window.example_scene._card_shadow.isEnabled() == (k >= 12)
        assert (not window.example_scene._accent4_chip.isHidden()) == (k >= 13)
        assert (not window.example_scene._surface3_tile.isHidden()) == (k >= 14)
        assert (not window.example_scene._inner_caption.isHidden()) == (k >= 15)
        if k >= 16:
            assert "1.5px solid rgb(" in window.example_scene._inner_panel.styleSheet()

    # Restore extracted unmodified palette and verify all 4 export formats to clipboard
    window.reset_button.click()
    window.extract_button.click()
    qapp.processEvents()
    current = window.results_panel.current_colors
    current_roles = window.results_panel.current_roles
    seen_formats: set[ExportFormat] = set()
    for idx in range(window.results_panel.export_combo.count()):
        window.results_panel.export_combo.setCurrentIndex(idx)
        window.results_panel.copy_button.click()
        qapp.processEvents()
        fmt = window.results_panel.selected_format()
        assert isinstance(fmt, ExportFormat)
        seen_formats.add(fmt)
        clip_text = QGuiApplication.clipboard().text()
        assert clip_text == export_palette(current, fmt, roles=current_roles, theme_name="alpine_kayak")
        if fmt in (ExportFormat.JSON_RGB, ExportFormat.JSON_HEX):
            parsed = json.loads(clip_text)
            assert list(parsed.keys()) == ["alpine_kayak"]
            assert set(parsed["alpine_kayak"].keys()) == {"background", "text", "accent", "surface"}
        elif fmt is ExportFormat.PYTHON_RGB:
            parsed = ast.literal_eval(clip_text)
            assert list(parsed.keys()) == ["alpine_kayak"]
            assert set(parsed["alpine_kayak"].keys()) == {"background", "text", "accent", "surface"}
    assert seen_formats == set(ExportFormat)

    # Editing theme name updates Copy output and ExampleScene headline
    window.results_panel.theme_name_edit.setText("Kayak Dawn")
    qapp.processEvents()
    window.results_panel.export_combo.setCurrentIndex(0)
    window.results_panel.copy_button.click()
    qapp.processEvents()
    renamed_export = json.loads(QGuiApplication.clipboard().text())
    assert list(renamed_export.keys()) == ["Kayak Dawn"]
    assert window.example_scene._headline.text() == "Kayak Dawn"

    # Reset restores defaults, image theme name, and unmodified extracted palette
    window.reset_button.click()
    qapp.processEvents()
    assert window.results_panel.theme_name == "alpine_kayak"
    assert window.color_count_spin.value() == 4
    assert all(slider.value() == 0 for slider in window.modifier_sliders.values())
    assert window.results_panel.current_colors == initial_colors
    window.close()
    window.deleteLater()
    qapp.processEvents()


def test_main_window_lock_role_swap_and_presets(
    qapp: QApplication,
    tmp_path: Path,
    sample_image_path: Path,
) -> None:
    win = MainWindow(preset_dir=tmp_path)
    assert win.load_image(sample_image_path)
    win.color_count_spin.setValue(4)
    win.extract_button.click()
    qapp.processEvents()

    # 1. Lock swatch 0, change ternary to Disparate, re-extract -> swatch 0 stays pinned
    pinned_rgb = win.results_panel.current_colors[0]
    win.results_panel.cards[0].lock_button.click()
    qapp.processEvents()
    assert win.results_panel.cards[0].lock_button.text() == "Locked"

    win.ternary_picker.set_weights(DistributionWeights(0.0, 1.0, 0.0), emit_signal=True)
    win.extract_button.click()
    qapp.processEvents()
    assert win.results_panel.current_colors[0] == pinned_rgb
    assert win.results_panel.cards[0].lock_button.isChecked()

    # 2. Swap role of swatch 0 with swatch 1's role and verify peer swap + modifier persistence
    role0_before = win.results_panel.cards[0].role_combo.currentText()
    role1_before = win.results_panel.cards[1].role_combo.currentText()
    assert role0_before != role1_before

    win.results_panel.cards[0].role_combo.setCurrentText(role1_before)
    qapp.processEvents()
    assert win.results_panel.cards[0].role_combo.currentText() == role1_before
    assert win.results_panel.cards[1].role_combo.currentText() == role0_before

    # Moving a modifier keeps the swapped roles
    win.modifier_sliders["warmth"].setValue(35)
    qapp.processEvents()
    assert win.results_panel.cards[0].role_combo.currentText() == role1_before
    assert win.results_panel.cards[1].role_combo.currentText() == role0_before

    # Copied JSON reflects the theme name, swapped role keys, and current colors
    win.results_panel.export_combo.setCurrentIndex(0)
    win.results_panel.copy_button.click()
    qapp.processEvents()
    exported = json.loads(QGuiApplication.clipboard().text())
    assert list(exported.keys()) == ["alpine_kayak"]
    inner = exported["alpine_kayak"]
    assert inner[role_to_key(role1_before)] == list(win.results_panel.current_colors[0])
    assert inner[role_to_key(role0_before)] == list(win.results_panel.current_colors[1])

    # Save preset with custom weights, modifier, palette, and swapped roles
    win.save_preset_by_name("Kayak Custom")
    assert win.preset_combo.currentText() == "Kayak Custom"
    saved_colors = win.results_panel.current_colors

    # Auto Roles restores algorithmic assignment
    win.results_panel.auto_roles_button.click()
    qapp.processEvents()
    auto_roles = [c.role_combo.currentText() for c in win.results_panel.cards]
    assert auto_roles == assign_theme_roles(win.results_panel.current_colors).role_by_index

    # Apply preset on a fresh MainWindow with no image loaded -> renders saved colors & roles
    win2 = MainWindow(preset_dir=tmp_path)
    assert win2.preset_combo.currentText() == "Kayak Custom"
    assert win2.apply_preset_by_name("Kayak Custom")
    qapp.processEvents()
    assert win2.results_panel.theme_name == "Kayak Custom"
    assert win2.results_panel.current_colors == saved_colors
    assert win2.results_panel.cards[0].role_combo.currentText() == role1_before
    assert win2.results_panel.cards[1].role_combo.currentText() == role0_before

    # Delete preset removes it from combo and store
    assert win2.delete_selected_preset()
    assert not win2.apply_preset_button.isEnabled()

    win.close()
    win2.close()
    win.deleteLater()
    win2.deleteLater()
    qapp.processEvents()


def test_main_window_three_way_theme_bias(
    qapp: QApplication,
    tmp_path: Path,
    sample_image_path: Path,
) -> None:
    win = MainWindow(preset_dir=tmp_path)
    assert win.current_theme_bias() is ThemeBias.OFF
    assert win.load_image(sample_image_path)

    # Light mode bias
    win.bias_buttons[ThemeBias.LIGHT].click()
    qapp.processEvents()
    assert win.current_extraction_config().theme_bias is ThemeBias.LIGHT
    win.extract_button.click()
    qapp.processEvents()
    light_bg_idx = win.results_panel.current_roles.index("Background")
    light_bg = win.results_panel.current_colors[light_bg_idx]

    # Save Light-biased preset
    win.save_preset_by_name("Alpine Light")

    # Dark mode bias
    win.bias_buttons[ThemeBias.DARK].click()
    qapp.processEvents()
    assert win.current_extraction_config().theme_bias is ThemeBias.DARK
    win.extract_button.click()
    qapp.processEvents()
    dark_bg_idx = win.results_panel.current_roles.index("Background")
    dark_bg = win.results_panel.current_colors[dark_bg_idx]

    assert relative_luminance(light_bg) > relative_luminance(dark_bg)

    # Reset returns bias to Off
    win.reset_button.click()
    qapp.processEvents()
    assert win.current_theme_bias() is ThemeBias.OFF

    # Applying saved Light preset restores Light bias
    assert win.apply_preset_by_name("Alpine Light")
    qapp.processEvents()
    assert win.current_theme_bias() is ThemeBias.LIGHT

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_main_window_export_file_dialog(
    qapp: QApplication,
    tmp_path: Path,
    sample_image_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    win = MainWindow(preset_dir=tmp_path)
    assert win.load_image(sample_image_path)
    win.extract_button.click()
    qapp.processEvents()

    captured_defaults: list[str] = []

    def _fake_save_dialog(_parent, _title, default_path: str, _file_filter: str):
        captured_defaults.append(default_path)
        return default_path, ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", _fake_save_dialog)

    # JSON export defaults to alpine_kayak.json
    win.results_panel.export_combo.setCurrentIndex(0)
    win.results_panel.export_button.click()
    qapp.processEvents()
    json_out = Path(captured_defaults[-1])
    assert json_out.name == "alpine_kayak.json"
    assert json_out.exists()
    assert list(json.loads(json_out.read_text(encoding="utf-8")).keys()) == ["alpine_kayak"]

    # Python export defaults to alpine_kayak.py
    py_idx = win.results_panel.export_combo.findText(ExportFormat.PYTHON_RGB.value)
    assert py_idx >= 0
    win.results_panel.export_combo.setCurrentIndex(py_idx)
    win.results_panel.export_button.click()
    qapp.processEvents()
    py_out = Path(captured_defaults[-1])
    assert py_out.name == "alpine_kayak.py"
    assert py_out.exists()
    assert list(ast.literal_eval(py_out.read_text(encoding="utf-8")).keys()) == ["alpine_kayak"]

    # CSS export defaults to alpine_kayak.css
    css_idx = win.results_panel.export_combo.findText(ExportFormat.CSS_VARS.value)
    assert css_idx >= 0
    win.results_panel.export_combo.setCurrentIndex(css_idx)
    win.results_panel.export_button.click()
    qapp.processEvents()
    css_out = Path(captured_defaults[-1])
    assert css_out.name == "alpine_kayak.css"
    assert css_out.exists()
    assert css_out.read_text(encoding="utf-8").startswith("/* alpine_kayak */\n:root {")

    # Cancelled save dialog writes nothing
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: ("", ""))
    win.results_panel.theme_name_edit.setText("cancelled_theme")
    win.results_panel.export_button.click()
    qapp.processEvents()
    assert not (tmp_path / "cancelled_theme.css").exists()

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_main_window_16_colors_end_to_end(
    qapp: QApplication,
    tmp_path: Path,
    sample_image_path: Path,
) -> None:
    win = MainWindow(preset_dir=tmp_path)
    assert (win.color_count_slider.minimum(), win.color_count_slider.maximum()) == (MIN_COLORS, MAX_COLORS)
    assert (win.color_count_spin.minimum(), win.color_count_spin.maximum()) == (MIN_COLORS, MAX_COLORS)

    assert win.load_image(sample_image_path)
    win.color_count_spin.setValue(MAX_COLORS)
    assert win.color_count_slider.value() == MAX_COLORS
    win.extract_button.click()
    qapp.processEvents()

    assert len(win.results_panel.cards) == MAX_COLORS
    assert win.example_scene.active_color_count == MAX_COLORS
    assert win.results_panel.cards[0].role_combo.count() == MAX_COLORS
    assert set(win.results_panel.current_roles) == set(ROLE_ORDER)

    # Swap role on card 15 with card 0's role
    role0 = win.results_panel.cards[0].role_combo.currentText()
    role15 = win.results_panel.cards[15].role_combo.currentText()
    win.results_panel.cards[15].role_combo.setCurrentText(role0)
    qapp.processEvents()
    assert win.results_panel.cards[15].role_combo.currentText() == role0
    assert win.results_panel.cards[0].role_combo.currentText() == role15

    # Clipboard JSON export contains all 16 normalized role keys
    win.results_panel.export_combo.setCurrentIndex(0)
    win.results_panel.copy_button.click()
    qapp.processEvents()
    exported = json.loads(QGuiApplication.clipboard().text())
    expected_keys = {role_to_key(r) for r in ROLE_ORDER}
    assert set(exported["alpine_kayak"].keys()) == expected_keys

    # Preset save and reload at 16 colors
    win.save_preset_by_name("Alpine 16")
    win2 = MainWindow(preset_dir=tmp_path)
    assert win2.apply_preset_by_name("Alpine 16")
    qapp.processEvents()
    assert win2.color_count_spin.value() == MAX_COLORS
    assert len(win2.results_panel.cards) == MAX_COLORS
    assert win2.results_panel.cards[15].role_combo.currentText() == role0

    # Offscreen grab at 1080x720 succeeds cleanly with 16 cards + ExampleScene effects
    win.show()
    qapp.processEvents()
    pixmap = win.grab()
    assert not pixmap.isNull()
    assert pixmap.width() >= 1080 and pixmap.height() >= 720

    win.close()
    win2.close()
    win.deleteLater()
    win2.deleteLater()
    qapp.processEvents()


def test_load_and_export_dialogs_remember_separate_folders(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    photos_a = tmp_path / "photos_a"
    photos_c = tmp_path / "photos_c"
    themes_b = tmp_path / "themes_b"
    for folder in (photos_a, photos_c, themes_b):
        folder.mkdir()
    image_a = photos_a / "alpine_kayak.png"
    image_c = photos_c / "harbor.png"
    make_synthetic_landscape().save(image_a)
    make_synthetic_landscape().save(image_c)
    settings = tmp_path / "settings.json"

    open_starts: list[str] = []
    save_starts: list[str] = []
    next_open: list[Path] = []

    def _fake_open_dialog(_parent, _title, start_dir: str, _filter: str):
        open_starts.append(start_dir)
        return str(next_open.pop(0)), ""

    def _fake_save_dialog(_parent, _title, default_path: str, _filter: str):
        save_starts.append(default_path)
        return str(themes_b / Path(default_path).name), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", _fake_open_dialog)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", _fake_save_dialog)

    win = MainWindow(preset_dir=tmp_path / "presets", settings_path=settings)
    # First run: nothing remembered yet, so Open starts outside any image folder.
    next_open.append(image_a)
    win.load_button.click()
    assert Path(open_starts[-1]) not in (photos_a, themes_b)

    # Before any export, Export suggests the image's folder; the user saves to B instead.
    win.extract_button.click()
    qapp.processEvents()
    win.results_panel.export_button.click()
    assert Path(save_starts[-1]).parent == photos_a
    assert (themes_b / "alpine_kayak.json").exists()

    # Exporting to B must not move the Open dialog; loading from C must not move Export.
    next_open.append(image_c)
    win.load_button.click()
    assert Path(open_starts[-1]) == photos_a
    win.extract_button.click()
    qapp.processEvents()
    win.results_panel.export_button.click()
    assert Path(save_starts[-1]) == themes_b / "harbor.json"
    win.close()

    # A new window (next app run) restores both folders independently.
    win2 = MainWindow(preset_dir=tmp_path / "presets", settings_path=settings)
    assert win2.default_open_dir() == photos_c
    next_open.append(image_a)
    win2.load_button.click()
    assert Path(open_starts[-1]) == photos_c
    win2.extract_button.click()
    qapp.processEvents()
    win2.results_panel.export_button.click()
    assert Path(save_starts[-1]) == themes_b / "alpine_kayak.json"

    # If the remembered export folder disappears mid-session, Export falls back to the
    # current image's folder (resolved when the dialog opens, not at load time).
    for leftover in themes_b.iterdir():
        leftover.unlink()
    themes_b.rmdir()
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda _p, _t, default_path, _f: (save_starts.append(default_path), ("", ""))[1],
    )
    win2.results_panel.export_button.click()
    assert Path(save_starts[-1]).parent == photos_a
    win2.close()
    win2.deleteLater()
    win.deleteLater()
    qapp.processEvents()


def test_exclude_background_workflow(qapp, tmp_path, monkeypatch):
    from threading import Event
    from time import monotonic

    from PIL import Image, ImageDraw
    from PySide6.QtTest import QTest

    from imagethemeextractor.core.background import detect_foreground

    photo = Image.new("RGB", (120, 80), "lime")
    ImageDraw.Draw(photo).rectangle((35, 20, 85, 60), fill="red")
    path = tmp_path / "subject.png"
    photo.save(path)
    blank = tmp_path / "blank.png"
    Image.new("RGB", photo.size, "gray").save(blank)
    calls = []
    release = Event()
    started = Event()

    def detector(image):
        calls.append(image)
        started.set()
        release.wait(5)
        return detect_foreground(image)

    monkeypatch.setattr("imagethemeextractor.ui.main_window.detect_foreground", detector)
    win = MainWindow(preset_dir=tmp_path)

    def finish():
        deadline = monotonic() + 5
        while win._detecting and monotonic() < deadline:
            QTest.qWait(10)
        assert not win._detecting

    assert not win.exclude_background.isEnabled()
    assert win.load_image(path)
    win.exclude_background.click()
    assert not win.extract_button.isEnabled()
    win.exclude_background.click()
    assert win.extract_button.isEnabled()
    win.exclude_background.click()
    release.set()
    finish()
    assert win.extract_button.isEnabled()
    assert win.image_view._masked_pixmap.toImage().pixelColor(0, 0).alpha() == 0
    win.extract_button.click()
    assert (255, 0, 0) in win._raw_result.raw_colors
    assert (0, 255, 0) not in win._raw_result.raw_colors
    win.exclude_background.click()
    win.extract_button.click()
    assert (0, 255, 0) in win._raw_result.raw_colors
    win.exclude_background.click()
    assert len(calls) == 1
    win.reset_button.click()
    assert not win.exclude_background.isChecked()

    # A previous photo's in-flight result must not replace the new photo's mask.
    release.clear()
    started.clear()
    win.load_image(path)
    win.exclude_background.click()
    assert started.wait(5)
    win.load_image(blank)
    assert not win.exclude_background.isChecked()
    win.exclude_background.click()
    release.set()
    finish()
    assert not win.extract_button.isEnabled()
    assert "No distinct subject" in win.mask_status.text()
    assert win._foreground_mask is None
    win.exclude_background.click()
    assert win.extract_button.isEnabled()
    win.close()


def test_cli_command_reproduces_displayed_export(qapp, tmp_path, sample_image_path):
    import shlex
    import subprocess
    import sys

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QPlainTextEdit, QPushButton

    photo = tmp_path / "Kayak's dawn.png"
    sample_image_path.rename(photo)
    win = MainWindow(preset_dir=tmp_path)
    win.load_image(photo)
    assert not win.results_panel.cli_button.isEnabled()
    win.extract_button.click()
    win.results_panel.cards[1].lock_button.click()
    win.ternary_picker.set_weights(DistributionWeights(0, 1, 0), emit_signal=True)
    win.extract_button.click()
    win.results_panel.cards[1].lock_button.click()
    win.color_count_spin.setValue(9)  # Pending UI edits don't describe this export.
    win.modifier_sliders["warmth"].setValue(40)
    panel = win.results_panel
    panel.set_theme_name("Kayak's dusk")
    panel.export_combo.setCurrentIndex(2)
    panel.cards[0].role_combo.setCurrentText(panel.current_roles[1])

    def copy_and_close():
        dialog = qapp.activeModalWidget()
        assert dialog.findChild(QPlainTextEdit).isReadOnly()
        next(btn for btn in dialog.findChildren(QPushButton) if btn.text() == "Copy").click()
        dialog.accept()

    QTimer.singleShot(0, copy_and_close)
    panel.cli_button.click()
    command = qapp.clipboard().text()
    if os.name == "nt":
        assert command.startswith("imagethemeextractor.cli ")
        subprocess.run(["powershell", "-NoProfile", "-Command", command], check=True)
    else:
        args = shlex.split(command)
        assert args[0] == "imagethemeextractor.cli"
        subprocess.run([sys.executable, "-m", "imagethemeextractor.cli", *args[1:]], check=True)
    assert Path(panel.default_export_path()).read_text() == panel.format_current_palette()[0] + "\n"
    win.close()


def test_cli_command_uses_relative_paths_within_pwd(qapp, tmp_path, sample_image_path, monkeypatch):
    import shlex
    import subprocess
    import sys

    photos_dir = tmp_path / "photos"
    photos_dir.mkdir()
    photo = photos_dir / "alpine_kayak.png"
    sample_image_path.rename(photo)
    export_dir = tmp_path / "exports"
    export_dir.mkdir()

    win = MainWindow(preset_dir=tmp_path)
    win.recent_dirs.set(EXPORT_DIR, export_dir)
    monkeypatch.chdir(tmp_path)
    win.load_image(photo)
    win.extract_button.click()

    args = shlex.split(win.cli_command())
    assert args[0] == "imagethemeextractor.cli"
    assert args[args.index("--source") + 1] == str(Path("photos/alpine_kayak.png"))
    assert args[args.index("--destination") + 1] == str(Path("exports/alpine_kayak.json"))
    subprocess.run([sys.executable, "-m", "imagethemeextractor.cli", *args[1:]], check=True)
    assert (export_dir / "alpine_kayak.json").read_text() == win.results_panel.format_current_palette()[0] + "\n"

    workdir = tmp_path / "workdir"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    outside_args = shlex.split(win.cli_command())
    assert Path(outside_args[outside_args.index("--source") + 1]).is_absolute()
    assert Path(outside_args[outside_args.index("--destination") + 1]).is_absolute()

    dash_photo = tmp_path / "-dash.png"
    photo.rename(dash_photo)
    monkeypatch.chdir(tmp_path)
    win.load_image(dash_photo)
    win.extract_button.click()
    dash_args = shlex.split(win.cli_command())
    assert dash_args[dash_args.index("--source") + 1] == f".{os.sep}-dash.png"
    subprocess.run([sys.executable, "-m", "imagethemeextractor.cli", *dash_args[1:]], check=True)
    assert (export_dir / "-dash.json").read_text() == win.results_panel.format_current_palette()[0] + "\n"

    from types import SimpleNamespace
    import imagethemeextractor.ui.main_window as main_window_mod

    monkeypatch.setattr(main_window_mod, "os", SimpleNamespace(name="nt", path=os.path, sep=os.sep))
    win_cmd = win.cli_command()
    assert win_cmd.startswith("imagethemeextractor.cli '")
    assert not win_cmd.startswith("uv ")
    win.close()


def test_color_exclusion_dropper_thresholds_and_cli(qapp, tmp_path):
    import shlex
    import subprocess
    import sys

    from PIL import Image, ImageDraw
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    photo = Image.new("RGB", (180, 90), (220, 40, 40))
    draw = ImageDraw.Draw(photo)
    draw.rectangle((60, 0, 119, 89), fill=(40, 180, 60))
    draw.rectangle((120, 0, 179, 89), fill=(35, 95, 220))
    photo_path = tmp_path / "tri_bands.png"
    photo.save(photo_path)

    win = MainWindow(preset_dir=tmp_path)
    win.resize(1080, 720)
    win.show()
    qapp.processEvents()

    assert not win.pick_exclude_button.isEnabled()
    assert win.load_image(photo_path)
    qapp.processEvents()
    assert win.pick_exclude_button.isEnabled()

    win.pick_exclude_button.click()
    assert win.image_view.picking_mode

    rect = win.image_view._image_rect()
    red_pt = QPoint(rect.x() + rect.width() // 6, rect.center().y())
    QTest.mouseClick(win.image_view, Qt.MouseButton.LeftButton, pos=red_pt)
    assert not win.image_view.picking_mode
    assert not win.pick_exclude_button.isChecked()
    assert len(win.color_exclusions.rows) == 1
    assert win.color_exclusions.exclusions()[0].color == (220, 40, 40)

    masked = win.image_view._masked_pixmap.toImage()
    assert masked.pixelColor(masked.width() // 6, masked.height() // 2).alpha() == 0
    assert masked.pixelColor(masked.width() // 2, masked.height() // 2).alpha() == 255
    assert masked.pixelColor((masked.width() * 5) // 6, masked.height() // 2).alpha() == 255

    win.pick_exclude_button.click()
    green_pt = QPoint(rect.x() + rect.width() // 2, rect.center().y())
    QTest.mouseClick(win.image_view, Qt.MouseButton.LeftButton, pos=green_pt)
    assert [e.color for e in win.color_exclusions.exclusions()] == [(220, 40, 40), (40, 180, 60)]

    masked = win.image_view._masked_pixmap.toImage()
    assert masked.pixelColor(masked.width() // 6, masked.height() // 2).alpha() == 0
    assert masked.pixelColor(masked.width() // 2, masked.height() // 2).alpha() == 0
    assert masked.pixelColor((masked.width() * 5) // 6, masked.height() // 2).alpha() == 255

    win.color_exclusions.rows[0].threshold_slider.setValue(25)
    assert win.color_exclusions.exclusions()[0].threshold == pytest.approx(0.25)
    assert win.color_exclusions.exclusions()[1].threshold == pytest.approx(0.10)

    win.extract_button.click()
    assert (35, 95, 220) in win._raw_result.raw_colors
    assert (220, 40, 40) not in win._raw_result.raw_colors
    assert (40, 180, 60) not in win._raw_result.raw_colors

    args = shlex.split(win.cli_command())
    assert args[0] == "imagethemeextractor.cli"
    exclude_args = [args[i + 1] for i, tok in enumerate(args) if tok == "--exclude-color"]
    assert exclude_args == ["dc2828:0.25", "28b43c:0.1"]
    subprocess.run([sys.executable, "-m", "imagethemeextractor.cli", *args[1:]], check=True)
    assert Path(win.results_panel.default_export_path()).read_text() == win.results_panel.format_current_palette()[0] + "\n"

    win.color_exclusions.rows[0].threshold_slider.setValue(100)
    assert not win.extract_button.isEnabled()
    assert "All pixels are excluded" in win.mask_status.text()
    win.color_exclusions.rows[0].threshold_slider.setValue(10)
    assert win.extract_button.isEnabled()

    win.color_exclusions.rows[0].remove_button.click()
    qapp.processEvents()
    assert len(win.color_exclusions.rows) == 1
    assert win.color_exclusions.exclusions()[0].color == (40, 180, 60)
    masked = win.image_view._masked_pixmap.toImage()
    assert masked.pixelColor(masked.width() // 6, masked.height() // 2).alpha() == 255
    assert masked.pixelColor(masked.width() // 2, masked.height() // 2).alpha() == 0

    win.pick_exclude_button.click()
    assert win.image_view.picking_mode
    QTest.keyClick(win, Qt.Key.Key_Escape)
    assert not win.image_view.picking_mode
    assert not win.pick_exclude_button.isChecked()

    win.reset_button.click()
    qapp.processEvents()
    assert len(win.color_exclusions.rows) == 0
    assert not win.color_exclusions.isVisible()
    assert not win.image_view._show_mask
    win.close()


def test_bias_buttons_update_theme_name(
    qapp: QApplication,
    tmp_path: Path,
    sample_image_path: Path,
) -> None:
    win = MainWindow(preset_dir=tmp_path)
    panel = win.results_panel
    assert win.load_image(sample_image_path)
    assert panel.theme_name == "alpine_kayak"

    win.bias_buttons[ThemeBias.LIGHT].click()
    qapp.processEvents()
    assert panel.theme_name == "alpine_kayak_light"
    win.bias_buttons[ThemeBias.DARK].click()
    qapp.processEvents()
    assert panel.theme_name == "alpine_kayak_dark"
    assert win.example_scene._headline.text() == "alpine_kayak_dark"
    assert Path(panel.default_export_path()).name.startswith("alpine_kayak_dark.")
    win.bias_buttons[ThemeBias.OFF].click()
    qapp.processEvents()
    assert panel.theme_name == "alpine_kayak"
    assert win.example_scene._headline.text() == "alpine_kayak"

    # Clicking the already-active button leaves a hand-typed name alone.
    win.bias_buttons[ThemeBias.DARK].click()
    panel.theme_name_edit.setText("custom")
    win.bias_buttons[ThemeBias.DARK].click()
    qapp.processEvents()
    assert panel.theme_name == "custom"
    win.bias_buttons[ThemeBias.LIGHT].click()
    qapp.processEvents()
    assert panel.theme_name == "custom_light"

    # Loading an image with Dark active seeds the name with the suffix.
    win.bias_buttons[ThemeBias.DARK].click()
    assert win.load_image(sample_image_path)
    assert panel.theme_name == "alpine_kayak_dark"

    # Reset returns Bias to Off and removes the suffix.
    win.reset_button.click()
    qapp.processEvents()
    assert win.current_theme_bias() is ThemeBias.OFF
    assert panel.theme_name == "alpine_kayak"

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_dark_preset_loads_with_dark_suffix(
    qapp: QApplication,
    tmp_path: Path,
    sample_image_path: Path,
) -> None:
    win = MainWindow(preset_dir=tmp_path)
    assert win.load_image(sample_image_path)
    win.bias_buttons[ThemeBias.DARK].click()
    win.extract_button.click()
    qapp.processEvents()
    win.save_preset_by_name("sunset")
    win.save_preset_by_name("dusk_light")

    # No image loaded: the preset name is normalized to the preset's bias.
    win2 = MainWindow(preset_dir=tmp_path)
    assert win2.apply_preset_by_name("sunset")
    qapp.processEvents()
    assert win2.results_panel.theme_name == "sunset_dark"
    assert win2.example_scene._headline.text() == "sunset_dark"
    assert win2.apply_preset_by_name("dusk_light")
    qapp.processEvents()
    assert win2.results_panel.theme_name == "dusk_dark"

    # Image loaded: the image-based name is kept and its suffix follows the preset's bias.
    win.bias_buttons[ThemeBias.OFF].click()
    assert win.results_panel.theme_name == "alpine_kayak"
    assert win.apply_preset_by_name("sunset")
    qapp.processEvents()
    assert win.current_theme_bias() is ThemeBias.DARK
    assert win.results_panel.theme_name == "alpine_kayak_dark"

    for w in (win, win2):
        w.close()
        w.deleteLater()
    qapp.processEvents()


def _wait_for_detection(win: MainWindow) -> None:
    from time import monotonic

    from PySide6.QtTest import QTest

    deadline = monotonic() + 10
    while win._detecting and monotonic() < deadline:
        QTest.qWait(10)
    assert not win._detecting


def test_save_and_open_recipe_round_trip(qapp, tmp_path, sample_image_path, monkeypatch):
    from imagethemeextractor import cli
    from imagethemeextractor.core.models import ColorExclusion

    monkeypatch.chdir(tmp_path)
    win = MainWindow(preset_dir=tmp_path)
    panel = win.results_panel
    assert not panel.save_recipe_button.isEnabled()
    assert win.load_image(sample_image_path)
    win.color_count_spin.setValue(6)
    win.ternary_picker.set_weights(DistributionWeights(0.6, 0.3, 0.1), emit_signal=True)
    win.bias_buttons[ThemeBias.DARK].click()
    win.color_exclusions.add_exclusion((250, 250, 250), 0.07)
    win.extract_button.click()
    win.results_panel.cards[1].lock_button.click()
    win.extract_button.click()
    assert panel.save_recipe_button.isEnabled()
    win.modifier_sliders["warmth"].setValue(25)
    panel.cards[0].role_combo.setCurrentText(panel.current_roles[2])
    panel.set_theme_name("Kayak Recipe")
    panel.set_selected_format(ExportFormat.CSS_VARS)
    qapp.processEvents()

    before = {
        "cli": win.cli_command(),
        "recipe": win.current_recipe(),
        "colors": panel.current_colors,
        "roles": panel.current_roles,
        "export_path": panel.default_export_path(),
        "weights": win.ternary_picker.weights,
    }
    assert before["recipe"].locks and before["recipe"].exclude_colors
    recipe_dir = tmp_path / "recipes"
    recipe_dir.mkdir()
    recipe_path = win.save_recipe_to(recipe_dir / "kayak.recipe.json")
    saved = json.loads(recipe_path.read_text(encoding="utf-8"))
    assert saved["kind"] == "imagethemeextractor.recipe"
    assert saved["source"] == "../alpine_kayak.png"
    assert list(saved["result"]["colors"]) == before["roles"]

    # Reset and load something else, then reopen.
    win.reset_button.click()
    other = tmp_path / "other.png"
    make_synthetic_landscape().transpose(0).save(other)
    assert win.load_image(other)
    assert win.open_recipe(recipe_path)
    qapp.processEvents()

    assert win.color_count_spin.value() == 6
    assert win.current_theme_bias() is ThemeBias.DARK
    assert win.ternary_picker.weights == before["weights"]
    assert win.color_exclusions.exclusions() == [ColorExclusion((250, 250, 250), 0.07)]
    assert win._extraction_locks == dict(before["recipe"].locks)
    assert win.modifier_sliders["warmth"].value() == 25
    assert panel.current_roles == before["roles"]
    assert panel.theme_name == "Kayak Recipe"
    assert panel.selected_format() is ExportFormat.CSS_VARS
    assert panel.default_export_path() == before["export_path"]
    assert panel.current_colors == before["colors"]
    assert win.cli_command() == before["cli"]

    # Replaying the recipe from the CLI writes the same file the GUI exports.
    gui_export = tmp_path / "gui_export.css"
    panel.export_to_file(gui_export)
    cli.main(["--recipe", str(recipe_path)])
    assert Path(before["export_path"]).read_text(encoding="utf-8") == gui_export.read_text(encoding="utf-8")

    # Renaming falls back to the default export path rule.
    panel.set_theme_name("Renamed")
    assert Path(panel.default_export_path()).name == "Renamed.css"

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_open_recipe_with_exclude_background(qapp, tmp_path):
    from PIL import Image, ImageDraw

    photo = Image.new("RGB", (120, 80), "lime")
    ImageDraw.Draw(photo).rectangle((35, 20, 85, 60), fill="red")
    path = tmp_path / "subject.png"
    photo.save(path)

    win = MainWindow(preset_dir=tmp_path)
    assert win.load_image(path)
    win.color_count_spin.setValue(2)
    win.exclude_background.click()
    _wait_for_detection(win)
    win.extract_button.click()
    colors = win.results_panel.current_colors
    recipe_path = win.save_recipe_to(tmp_path / "subject.recipe.json")

    win2 = MainWindow(preset_dir=tmp_path)
    assert win2.open_recipe(recipe_path)
    _wait_for_detection(win2)
    qapp.processEvents()
    assert win2.exclude_background.isChecked()
    assert win2._extracted_with_mask
    assert win2.results_panel.current_colors == colors
    assert win2.cli_command() == win.cli_command()

    for w in (win, win2):
        w.close()
        w.deleteLater()
    qapp.processEvents()


def test_open_recipe_missing_image(qapp, tmp_path, sample_image_path):
    from imagethemeextractor.core.recipes import Recipe, save_recipe

    recipe_path = save_recipe(
        Recipe(destination=tmp_path / "out.json", source=tmp_path / "gone" / "missing.png", num_colors=3),
        tmp_path / "missing.recipe.json",
    )
    win = MainWindow(preset_dir=tmp_path)
    asked = []
    win._locate_missing_image = lambda missing: asked.append(missing) or None
    assert not win.open_recipe(recipe_path)
    assert asked == [tmp_path / "gone" / "missing.png"]
    assert "not found" in win.statusBar().currentMessage()
    assert win._raw_result is None

    win._locate_missing_image = lambda missing: sample_image_path
    assert win.open_recipe(recipe_path)
    assert win.current_recipe().source == sample_image_path
    assert len(win.results_panel.current_colors) == 3

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_open_invalid_recipe_warns(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))
    path = tmp_path / "future.recipe.json"
    path.write_text(json.dumps({"kind": "imagethemeextractor.recipe", "schema_version": 2}), encoding="utf-8")
    win = MainWindow(preset_dir=tmp_path)
    assert not win.open_recipe(path)
    assert len(warnings) == 1 and "newer" in warnings[0][2]

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_open_palette_recipe_unloads_image(qapp, tmp_path, sample_image_path):
    from imagethemeextractor.core.recipes import Recipe, save_recipe

    recipe_path = save_recipe(
        Recipe(
            destination=tmp_path / "pal.json",
            palette=((35, 39, 44), (213, 220, 230), (74, 111, 55), (39, 68, 39)),
            num_colors=4,
            theme_name="pal",
            format="json-hex",
        ),
        tmp_path / "pal.recipe.json",
    )
    win = MainWindow(preset_dir=tmp_path)
    assert win.load_image(sample_image_path)
    win.extract_button.click()
    assert win.open_recipe(recipe_path)
    assert win._image_path is None and not win.extract_button.isEnabled()
    assert sorted(win.results_panel.current_colors) == sorted(
        [(35, 39, 44), (213, 220, 230), (74, 111, 55), (39, 68, 39)]
    )
    assert win.results_panel.theme_name == "pal"
    assert "--palette" in win.cli_command()
    assert win.results_panel.default_export_path() == str(tmp_path / "pal.json")

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_open_recipe_keeps_stored_theme_name_with_bias(qapp, tmp_path, sample_image_path):
    from imagethemeextractor.core.recipes import Recipe, save_recipe

    recipe_path = save_recipe(
        Recipe(destination=tmp_path / "plain.json", source=sample_image_path, num_colors=3,
               theme_bias=ThemeBias.DARK, theme_name="plain"),
        tmp_path / "plain.recipe.json",
    )
    win = MainWindow(preset_dir=tmp_path)
    assert win.open_recipe(recipe_path)
    assert win.current_theme_bias() is ThemeBias.DARK
    assert win.results_panel.theme_name == "plain"
    # A later Bias click still applies the suffix rule.
    win.bias_buttons[ThemeBias.LIGHT].click()
    assert win.results_panel.theme_name == "plain_light"

    win.close()
    win.deleteLater()
    qapp.processEvents()
