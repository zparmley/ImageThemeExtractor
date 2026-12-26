"""Main 2x2 desktop window for ImageThemeExtractor."""

from __future__ import annotations

import dataclasses
import os
import shlex
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from PySide6.QtCore import QObject, QRunnable, QStandardPaths, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QStackedWidget,
    QApplication,
    QDialog,
    QPlainTextEdit,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from imagethemeextractor.core.app_paths import default_settings_path
from imagethemeextractor.core.background import NoSubjectFound, detect_foreground
from imagethemeextractor.core.color_exclusions import (
    build_color_exclusion_mask,
    build_preview_oklab,
    combine_keep_masks,
    keep_mask_from_oklab,
)
from imagethemeextractor.core.color_space import rgb_to_hex
from imagethemeextractor.core.exporters import ExportFormat
from imagethemeextractor.core.extractor import run_extraction
from imagethemeextractor.core.models import (
    DEFAULT_EXCLUSION_THRESHOLD,
    MAX_COLORS,
    MIN_COLORS,
    RGB,
    ColorExclusion,
    DistributionWeights,
    ExtractionConfig,
    ExtractionDriver,
    ModifierConfig,
    PaletteResult,
    ThemeAssignment,
    ThemeBias,
)
from imagethemeextractor.core.modifiers import apply_modifiers
from imagethemeextractor.core.presets import PresetStore, ThemePreset
from imagethemeextractor.core.recent_dirs import EXPORT_DIR, LOAD_DIR, RecentDirs
from imagethemeextractor.core.recipes import (
    FORMAT_KEYS,
    Recipe,
    default_recipe_filename,
    load_recipe,
    recipe_cli_args,
    save_recipe,
)
from imagethemeextractor.core.theme_names import apply_bias_suffix
from imagethemeextractor.core.theme_roles import (
    TERMINAL_ROLES,
    is_terminal_roles,
    assign_theme_roles,
    build_theme_assignment,
    swap_theme_role,
)
from imagethemeextractor.ui.widgets.color_exclusions import ColorExclusionListWidget
from imagethemeextractor.ui.widgets.example_scene import ExampleSceneWidget
from imagethemeextractor.ui.widgets.terminal_preview import TerminalPreviewWidget
from imagethemeextractor.ui.widgets.image_view import ImageViewWidget
from imagethemeextractor.ui.widgets.results_panel import ResultsPanelWidget
from imagethemeextractor.ui.widgets.ternary_picker import TernaryPickerWidget


class _MaskSignals(QObject):
    finished = Signal(int, object, str)


class _DetectBackground(QRunnable):
    def __init__(self, image: Image.Image, revision: int) -> None:
        super().__init__()
        self.image = image
        self.revision = revision
        self.signals = _MaskSignals()

    def run(self) -> None:
        try:
            mask = detect_foreground(self.image)
        except NoSubjectFound as exc:
            self.signals.finished.emit(self.revision, None, str(exc))
        except Exception:
            self.signals.finished.emit(self.revision, None, "Background detection failed.")
        else:
            self.signals.finished.emit(self.revision, mask, "")


def _format_cli_path(path: Path, cwd: Path | None = None) -> str:
    """Return path relative to cwd when inside cwd, otherwise an absolute path."""
    base = cwd if cwd is not None else Path.cwd()
    absolute = Path(os.path.normpath(path.absolute()))
    base_abs = Path(os.path.normpath(base.absolute()))
    try:
        rel = absolute.relative_to(base_abs)
    except ValueError:
        try:
            rel = path.resolve().relative_to(base.resolve())
        except ValueError:
            return str(absolute)
    rel_str = str(rel)
    if rel_str.startswith("-"):
        return f".{os.sep}{rel_str}"
    return rel_str


class MainWindow(QMainWindow):
    """Primary ImageThemeExtractor application window."""

    def __init__(self, preset_dir: Path | None = None, settings_path: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle("ImageThemeExtractor")
        self.resize(1080, 720)

        self.preset_store = PresetStore(preset_dir)
        self.recent_dirs = RecentDirs(settings_path or default_settings_path())
        self._image_path: Path | None = None
        self._pil_image: Image.Image | None = None
        self._image_revision = 0
        self._foreground_mask: Image.Image | None = None
        self._foreground_error: str = ""
        self._preview_oklab: np.ndarray | None = None
        self._detecting = False
        self._mask_pool = QThreadPool(self)
        self._mask_pool.setMaxThreadCount(1)
        self._extracted_with_mask = False
        self._extracted_exclusions: list[ColorExclusion] = []
        # What the shown palette was extracted from; None for saved palettes (nothing to re-extract).
        self._extracted_inputs: tuple | None = None
        self._repick_index: int | None = None
        self._extraction_locks: dict[int, RGB] = {}
        self._raw_result: PaletteResult | None = None
        self._locked_raw_colors: dict[int, RGB] = {}
        self._custom_role_by_index: list[str] | None = None
        self._current_assignment: ThemeAssignment | None = None
        self._current_modified_colors: list[RGB] = []
        self._seed = 42
        self._pending_recipe: Recipe | None = None
        self._applied_bias = ThemeBias.OFF

        central = QWidget()
        self.setCentralWidget(central)

        grid = QGridLayout(central)
        grid.setContentsMargins(12, 12, 12, 8)
        grid.setSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 1)

        # 1. Top-Left: Extract Settings
        settings_box = self._build_settings_group()
        grid.addWidget(settings_box, 0, 0)

        # 2. Top-Right: Example Scene
        scene_box = QGroupBox("Example Scene")
        scene_layout = QVBoxLayout(scene_box)
        scene_layout.setContentsMargins(10, 10, 10, 10)
        self.example_scene = ExampleSceneWidget()
        self.terminal_preview = TerminalPreviewWidget()
        self.scene_stack = QStackedWidget()
        self.scene_stack.addWidget(self.example_scene)
        self.scene_stack.addWidget(self.terminal_preview)
        scene_layout.addWidget(self.scene_stack)
        self._scene_box = scene_box
        grid.addWidget(scene_box, 0, 1)

        # 3. Bottom-Left: Image View
        image_box = QGroupBox("Image View")
        image_layout = QVBoxLayout(image_box)
        image_layout.setContentsMargins(10, 10, 10, 10)
        self.image_view = ImageViewWidget()
        self.image_view.imageDropped.connect(self.load_image)
        self.image_view.colorPicked.connect(self._on_exclude_color_picked)
        self.image_view.pickingCancelled.connect(self._cancel_color_picking)
        image_layout.addWidget(self.image_view, stretch=1)
        mask_row = QHBoxLayout()
        self.exclude_background = QCheckBox("Exclude Background")
        self.exclude_background.setEnabled(False)
        self.exclude_background.toggled.connect(self._toggle_background)
        mask_row.addWidget(self.exclude_background)
        self.pick_exclude_button = QPushButton("Exclude Color")
        self.pick_exclude_button.setCheckable(True)
        self.pick_exclude_button.setEnabled(False)
        self.pick_exclude_button.setStyleSheet(
            "QPushButton { background-color: #FFFFFF; color: #4A5362; border: 1px solid #C6CDD8; "
            "border-radius: 4px; padding: 3px 10px; font-size: 11px; font-weight: 500; }"
            "QPushButton:hover:enabled { background-color: #EFF2F6; border-color: #9FA9B8; }"
            "QPushButton:disabled { color: #9BA3B0; background-color: #ECEFF3; }"
            "QPushButton:checked { background-color: #E3EDFF; color: #1E54BA; border: 1px solid #2E6CDC; "
            "font-weight: 600; }"
        )
        self.pick_exclude_button.toggled.connect(self._on_pick_exclude_toggled)
        mask_row.addWidget(self.pick_exclude_button)
        self.clear_exclusions_button = QPushButton("Clear")
        self.clear_exclusions_button.setVisible(False)
        self.clear_exclusions_button.clicked.connect(self._clear_color_exclusions)
        mask_row.addWidget(self.clear_exclusions_button)
        self.mask_status = QLabel()
        self.mask_status.setWordWrap(True)
        mask_row.addWidget(self.mask_status, stretch=1)
        image_layout.addLayout(mask_row)
        self.color_exclusions = ColorExclusionListWidget()
        self.color_exclusions.exclusionsChanged.connect(self._on_color_exclusions_changed)
        self.color_exclusions.repickRequested.connect(self._start_repick_color)
        image_layout.addWidget(self.color_exclusions)
        grid.addWidget(image_box, 1, 0)

        # 4. Bottom-Right: Extract Results
        results_box = QGroupBox("Extract Results")
        results_layout = QVBoxLayout(results_box)
        results_layout.setContentsMargins(10, 10, 10, 10)
        self.results_panel = ResultsPanelWidget()
        self.results_panel.cli_button.clicked.connect(self.show_cli_command)
        # Save Recipe… sits beside Open Recipe… (an extra button in the export bar would widen the
        # window). The results panel still enables it together with CLI Command.
        self.save_recipe_button = self.results_panel.save_recipe_button
        self.save_recipe_button.clicked.connect(self._prompt_save_recipe)
        self._settings_btn_row.insertWidget(2, self.save_recipe_button)
        self.results_panel.colorCopied.connect(self._on_color_copied)
        self.results_panel.paletteCopied.connect(self._on_palette_copied)
        self.results_panel.paletteExported.connect(self._on_palette_exported)
        self.results_panel.lockToggled.connect(self._on_lock_toggled)
        self.results_panel.roleChangeRequested.connect(self._on_role_change_requested)
        self.results_panel.autoRolesRequested.connect(self._on_auto_roles_requested)
        self.results_panel.themeNameChanged.connect(self.example_scene.set_title)
        self.results_panel.themeNameChanged.connect(self.terminal_preview.set_title)
        results_layout.addWidget(self.results_panel)
        grid.addWidget(results_box, 1, 1)

        self._refresh_preset_list()
        self.results_panel.set_export_dir_provider(self.default_export_dir)
        self.statusBar().showMessage("Ready — load a photograph or apply a saved preset")

    def _build_settings_group(self) -> QGroupBox:
        box = QGroupBox("Extract Settings")
        root = QVBoxLayout(box)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Top preset bar
        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        preset_lbl = QLabel("Preset")
        preset_row.addWidget(preset_lbl)

        self.preset_combo = QComboBox()
        self.preset_combo.setMinimumWidth(140)
        preset_row.addWidget(self.preset_combo, stretch=1)

        self.apply_preset_button = QPushButton("Apply")
        self.apply_preset_button.clicked.connect(self._apply_selected_preset)
        preset_row.addWidget(self.apply_preset_button)

        self.save_preset_button = QPushButton("Save")
        self.save_preset_button.clicked.connect(self._prompt_save_preset)
        preset_row.addWidget(self.save_preset_button)

        self.delete_preset_button = QPushButton("Delete")
        self.delete_preset_button.clicked.connect(self.delete_selected_preset)
        preset_row.addWidget(self.delete_preset_button)

        root.addLayout(preset_row)

        # Middle split: Ternary picker (left) + Color count & 4 modifiers (right)
        body = QHBoxLayout()
        body.setSpacing(12)

        self.ternary_picker = TernaryPickerWidget()
        self.ternary_picker.weightsChanged.connect(self._on_extraction_input_changed)
        body.addWidget(self.ternary_picker, stretch=5)

        controls_col = QVBoxLayout()
        controls_col.setSpacing(6)

        # Number of colors [2..16]
        count_row = QHBoxLayout()
        count_row.setSpacing(6)
        count_lbl = QLabel("Colors")
        count_lbl.setMinimumWidth(68)
        self.color_count_slider = QSlider(Qt.Orientation.Horizontal)
        self.color_count_slider.setRange(MIN_COLORS, MAX_COLORS)
        self.color_count_slider.setValue(4)
        self.color_count_spin = QSpinBox()
        self.color_count_spin.setRange(MIN_COLORS, MAX_COLORS)
        self.color_count_spin.setValue(4)
        self.color_count_slider.valueChanged.connect(self.color_count_spin.setValue)
        self.color_count_spin.valueChanged.connect(self.color_count_slider.setValue)
        self.color_count_spin.valueChanged.connect(self._on_extraction_input_changed)
        count_row.addWidget(count_lbl)
        count_row.addWidget(self.color_count_slider, stretch=1)
        count_row.addWidget(self.color_count_spin)
        controls_col.addLayout(count_row)

        # Three-way theme bias: Off | Light | Dark
        bias_row = QHBoxLayout()
        bias_row.setSpacing(4)
        bias_lbl = QLabel("Bias")
        bias_lbl.setMinimumWidth(68)
        bias_row.addWidget(bias_lbl)

        self.bias_group = QButtonGroup(self)
        self.bias_group.setExclusive(True)
        self.bias_buttons: dict[ThemeBias, QPushButton] = {}
        bias_btn_style = (
            "QPushButton { background-color: #FFFFFF; color: #4A5362; border: 1px solid #C6CDD8; "
            "border-radius: 4px; padding: 3px 8px; font-size: 11px; font-weight: 500; }"
            "QPushButton:checked { background-color: #E3EDFF; color: #1E54BA; border: 1px solid #2E6CDC; "
            "font-weight: 600; }"
        )
        for bias_opt, title in (
            (ThemeBias.OFF, "Off"),
            (ThemeBias.LIGHT, "Light"),
            (ThemeBias.DARK, "Dark"),
        ):
            btn = QPushButton(title)
            btn.setCheckable(True)
            btn.setChecked(bias_opt is ThemeBias.OFF)
            btn.setStyleSheet(bias_btn_style)
            self.bias_group.addButton(btn)
            self.bias_buttons[bias_opt] = btn
            bias_row.addWidget(btn, stretch=1)

        self.bias_group.buttonClicked.connect(self._on_bias_changed)
        controls_col.addLayout(bias_row)

        # Extraction driver: Balance (pick colors, then assign roles) | Slots (fill each role)
        driver_row = QHBoxLayout()
        driver_row.setSpacing(4)
        driver_lbl = QLabel("Driver")
        driver_lbl.setMinimumWidth(68)
        driver_row.addWidget(driver_lbl)
        self.driver_group = QButtonGroup(self)
        self.driver_group.setExclusive(True)
        self.driver_buttons: dict[ExtractionDriver, QPushButton] = {}
        for driver_opt, title, tip in (
            (
                ExtractionDriver.BALANCE,
                "Balance",
                "Pick colors that represent the image's overall balance, then assign roles to them.",
            ),
            (
                ExtractionDriver.SLOTS,
                "Slots",
                "Fill each role (Background, Text, Accent…) directly from the image, nudging "
                "colors only as far as each role needs. The triangle ranks candidates within a role.",
            ),
            (
                ExtractionDriver.TERMINAL,
                "Terminal",
                "Fill the 22 terminal slots (background, foreground, the 16 ANSI colors, cursor, "
                "selection) directly from the image, for the Ghostty and Kitty exports. "
                "The color count does not apply.",
            ),
        ):
            btn = QPushButton(title)
            btn.setCheckable(True)
            btn.setChecked(driver_opt is ExtractionDriver.BALANCE)
            btn.setStyleSheet(bias_btn_style)
            btn.setToolTip(tip)
            self.driver_group.addButton(btn)
            self.driver_buttons[driver_opt] = btn
            driver_row.addWidget(btn, stretch=1)
        self.driver_group.buttonClicked.connect(self._on_driver_changed)
        controls_col.addLayout(driver_row)

        # Post-extraction OKLCH modifiers
        self.modifier_sliders: dict[str, QSlider] = {}
        self._modifier_labels: dict[str, QLabel] = {}
        modifier_defs = [
            ("warmth", "Warmth"),
            ("saturation", "Saturation"),
            ("lightness", "Lightness"),
            ("depth", "Depth"),
        ]
        for key, label_text in modifier_defs:
            row = QHBoxLayout()
            row.setSpacing(6)
            lbl = QLabel(label_text)
            lbl.setMinimumWidth(68)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(-100, 100)
            slider.setValue(0)
            slider.setSingleStep(5)
            val_lbl = QLabel("0")
            val_lbl.setMinimumWidth(34)
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            val_lbl.setStyleSheet("font-family: Menlo, Monaco, monospace; font-size: 11px; color: #525B69;")

            slider.valueChanged.connect(self._make_modifier_handler(key, val_lbl))

            row.addWidget(lbl)
            row.addWidget(slider, stretch=1)
            row.addWidget(val_lbl)
            controls_col.addLayout(row)

            self.modifier_sliders[key] = slider
            self._modifier_labels[key] = val_lbl

        controls_col.addStretch(1)
        body.addLayout(controls_col, stretch=6)
        root.addLayout(body, stretch=1)

        # Bottom action buttons matching mockup: Load | Reset | Extract
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.load_button = QPushButton("Load Photo")
        self.load_button.clicked.connect(self._open_file_dialog)

        self.open_recipe_button = QPushButton("Open Recipe…")
        self.open_recipe_button.setToolTip("Restore a saved recipe: image, settings, roles, name, and export path")
        self.open_recipe_button.clicked.connect(self._open_recipe_dialog)

        self.reset_button = QPushButton("Reset")
        self.reset_button.clicked.connect(self.reset_settings)

        self.extract_button = QPushButton("Extract")
        self.extract_button.setObjectName("primaryButton")
        self.extract_button.setEnabled(False)
        self.extract_button.clicked.connect(self.extract_current_image)

        btn_row.addWidget(self.load_button)
        btn_row.addWidget(self.open_recipe_button)
        btn_row.addStretch(1)
        btn_row.addWidget(self.reset_button)
        btn_row.addStretch(1)
        btn_row.addWidget(self.extract_button)
        root.addLayout(btn_row)
        self._settings_btn_row = btn_row

        return box

    def _make_modifier_handler(self, key: str, val_lbl: QLabel):
        def _handler(val: int) -> None:
            prefix = "+" if val > 0 else ""
            val_lbl.setText(f"{prefix}{val}")
            if self._raw_result is not None:
                self._refresh_modified_palette()

        return _handler

    def _set_modifier_sliders(self, modifiers: ModifierConfig) -> None:
        values = {
            "warmth": round(modifiers.warmth * 100),
            "saturation": round(modifiers.saturation * 100),
            "lightness": round(modifiers.lightness * 100),
            "depth": round(modifiers.depth * 100),
        }
        for key, slider in self.modifier_sliders.items():
            val = values[key]
            slider.blockSignals(True)
            slider.setValue(val)
            slider.blockSignals(False)
            prefix = "+" if val > 0 else ""
            self._modifier_labels[key].setText(f"{prefix}{val}")

    def current_theme_bias(self) -> ThemeBias:
        for bias_opt, btn in self.bias_buttons.items():
            if btn.isChecked():
                return bias_opt
        return ThemeBias.OFF

    def set_theme_bias(self, bias: ThemeBias) -> None:
        self.bias_group.blockSignals(True)
        self.bias_buttons[bias].setChecked(True)
        self.bias_group.blockSignals(False)
        self._applied_bias = bias
        self._apply_bias_to_theme_name(bias)

    def _apply_bias_to_theme_name(self, bias: ThemeBias) -> None:
        current = self.results_panel.theme_name_edit.text()
        updated = apply_bias_suffix(current, bias)
        if updated != current:
            self.results_panel.set_theme_name(updated)

    def _on_bias_changed(self, _button: QPushButton) -> None:
        # buttonClicked also fires for the already-checked button; only a real change renames.
        bias = self.current_theme_bias()
        if bias is not self._applied_bias:
            self._applied_bias = bias
            self._apply_bias_to_theme_name(bias)
        self._custom_role_by_index = None
        if self._raw_result is not None:
            self._refresh_modified_palette()
            if self._raw_result.roles is not None and self._raw_result.config.theme_bias is not bias:
                # Slot colors were chosen for a bias; reassigning roles alone would undo that.
                self.statusBar().showMessage("Click Extract to refill the slots for this bias")

    def current_driver(self) -> ExtractionDriver:
        for driver_opt, btn in self.driver_buttons.items():
            if btn.isChecked():
                return driver_opt
        return ExtractionDriver.BALANCE

    def set_driver(self, driver: ExtractionDriver) -> None:
        self.driver_group.blockSignals(True)
        self.driver_buttons[driver].setChecked(True)
        self.driver_group.blockSignals(False)
        self._sync_count_controls()

    def _sync_count_controls(self) -> None:
        terminal = self.current_driver() is ExtractionDriver.TERMINAL
        tip = "The Terminal driver always fills 22 slots" if terminal else ""
        for widget in (self.color_count_slider, self.color_count_spin):
            widget.setEnabled(not terminal)
            widget.setToolTip(tip)

    def _on_driver_changed(self, _button: QPushButton) -> None:
        self._sync_count_controls()
        self._on_extraction_input_changed()
        if self._raw_result is not None and self._raw_result.config.driver is not self.current_driver():
            self.statusBar().showMessage(f"Click Extract to fill the palette with the {self.current_driver().value} driver")

    def current_extraction_config(self) -> ExtractionConfig:
        return ExtractionConfig(
            num_colors=int(self.color_count_spin.value()),
            weights=self.ternary_picker.weights,
            seed=self._seed,
            theme_bias=self.current_theme_bias(),
            driver=self.current_driver(),
        )

    def current_modifier_config(self) -> ModifierConfig:
        return ModifierConfig(
            warmth=self.modifier_sliders["warmth"].value() / 100.0,
            saturation=self.modifier_sliders["saturation"].value() / 100.0,
            lightness=self.modifier_sliders["lightness"].value() / 100.0,
            depth=self.modifier_sliders["depth"].value() / 100.0,
        )

    def _refresh_preset_list(self, select_name: str | None = None) -> None:
        presets = self.preset_store.list_presets()
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        if not presets:
            self.preset_combo.addItem("No saved presets", None)
            self.preset_combo.setEnabled(False)
            self.apply_preset_button.setEnabled(False)
            self.delete_preset_button.setEnabled(False)
        else:
            for preset in presets:
                self.preset_combo.addItem(preset.name, preset.name)
            self.preset_combo.setEnabled(True)
            self.apply_preset_button.setEnabled(True)
            self.delete_preset_button.setEnabled(True)
            if select_name:
                idx = self.preset_combo.findData(select_name)
                if idx >= 0:
                    self.preset_combo.setCurrentIndex(idx)
        self.preset_combo.blockSignals(False)

    def _prompt_save_preset(self) -> None:
        default_name = (
            self.results_panel.theme_name
            or self.preset_combo.currentData()
            or "My Theme Preset"
        )
        name, ok = QInputDialog.getText(self, "Save Preset", "Preset name:", text=str(default_name))
        if not ok or not name.strip():
            return
        try:
            self.save_preset_by_name(name.strip())
        except Exception as exc:
            QMessageBox.warning(self, "Save Preset Failed", str(exc))

    def save_preset_by_name(self, name: str) -> ThemePreset:
        extraction = self.current_extraction_config()
        modifiers = self.current_modifier_config()
        colors = list(self._raw_result.raw_colors) if self._raw_result is not None else None
        roles = (
            list(self._current_assignment.role_by_index)
            if self._current_assignment is not None and colors is not None
            else None
        )
        preset = ThemePreset(
            name=name,
            extraction=extraction,
            modifiers=modifiers,
            colors=colors,
            role_by_index=roles,
        )
        self.preset_store.save_preset(preset)
        self._refresh_preset_list(select_name=preset.name)
        self.statusBar().showMessage(f"Saved preset '{preset.name}'", 3000)
        return preset

    def _apply_selected_preset(self) -> None:
        name = self.preset_combo.currentData()
        if isinstance(name, str) and name:
            self.apply_preset_by_name(name)

    def apply_preset_by_name(self, name: str) -> bool:
        try:
            preset = self.preset_store.load_preset(name)
        except Exception as exc:
            QMessageBox.warning(self, "Load Preset Failed", str(exc))
            return False

        self.color_count_spin.setValue(preset.extraction.num_colors)
        self.ternary_picker.set_weights(preset.extraction.weights, emit_signal=False)
        self.set_theme_bias(preset.extraction.theme_bias)
        self.set_driver(preset.extraction.driver)
        self._set_modifier_sliders(preset.modifiers)
        self._locked_raw_colors.clear()
        self._custom_role_by_index = (
            list(preset.role_by_index)
            if preset.role_by_index and len(preset.role_by_index) == preset.extraction.num_colors
            else None
        )

        if self._pil_image is not None:
            if self.extract_button.isEnabled():
                self.extract_current_image()
                self.statusBar().showMessage(f"Applied preset '{preset.name}' to loaded image", 3000)
            else:
                self.statusBar().showMessage(f"Applied preset settings '{preset.name}' — review the mask before extracting")
            return True

        if preset.colors is not None:
            self._raw_result = PaletteResult(
                raw_colors=list(preset.colors),
                prominences=[0.0] * len(preset.colors),
                config=preset.extraction,
                roles=TERMINAL_ROLES if preset.extraction.driver is ExtractionDriver.TERMINAL else None,
            )
            self._extracted_inputs = None
            self.results_panel.set_theme_name(apply_bias_suffix(preset.name, preset.extraction.theme_bias))
            self._refresh_modified_palette()
            self.statusBar().showMessage(f"Loaded saved palette from preset '{preset.name}'", 3000)
            return True

        self.statusBar().showMessage(f"Applied preset settings '{preset.name}' (load an image to extract)", 3000)
        return True

    def delete_selected_preset(self) -> bool:
        name = self.preset_combo.currentData()
        if not isinstance(name, str) or not name:
            return False
        removed = self.preset_store.delete_preset(name)
        self._refresh_preset_list()
        if removed:
            self.statusBar().showMessage(f"Deleted preset '{name}'", 3000)
        return removed

    def default_open_dir(self) -> Path:
        """Start folder for the Open dialog: last image folder, else Pictures, else home."""
        remembered = self.recent_dirs.get(LOAD_DIR)
        if remembered is not None:
            return remembered
        pictures = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        if pictures and Path(pictures).is_dir():
            return Path(pictures)
        return Path.home()

    def default_export_dir(self) -> Path | None:
        """Start folder for Export: last export folder, else the loaded image's folder."""
        remembered = self.recent_dirs.get(EXPORT_DIR)
        if remembered is not None:
            return remembered
        if self._image_path is not None and self._image_path.parent.is_dir():
            return self._image_path.parent
        return None

    def _open_file_dialog(self) -> None:
        # Always pass an explicit start folder: with "" the native macOS panel reuses the
        # app-wide last folder, which it shares with the Export (save) panel.
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Photograph",
            str(self.default_open_dir()),
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tiff *.tif *.gif)",
        )
        if file_path:
            self.load_image(file_path)

    def load_image(self, path: str | Path) -> bool:
        resolved = Path(path)
        try:
            with Image.open(resolved) as opened:
                img = ImageOps.exif_transpose(opened)
        except Exception as exc:
            QMessageBox.warning(self, "Could Not Open Image", f"Failed to load {resolved.name}:\n{exc}")
            return False

        self._image_path = resolved
        self._pil_image = img
        self._image_revision += 1
        self._seed = 42
        self._pending_recipe = None
        self._mask_pool.clear()
        self._detecting = False
        self._foreground_mask = None
        self._foreground_error = ""
        self._preview_oklab = None
        self._extracted_exclusions = []
        self._cancel_color_picking()
        self.color_exclusions.clear()
        self.exclude_background.setChecked(False)
        self.exclude_background.setEnabled(True)
        self.pick_exclude_button.setEnabled(True)
        self.clear_exclusions_button.setVisible(False)
        self.mask_status.clear()
        self._raw_result = None
        self._locked_raw_colors.clear()
        self._custom_role_by_index = None
        self._current_assignment = None
        self._current_modified_colors = []
        self.image_view.set_pil_image(img)
        self.example_scene.clear()
        self.terminal_preview.clear()
        self.scene_stack.setCurrentWidget(self.example_scene)
        self._scene_box.setTitle("Example Scene")
        self.results_panel.clear()
        self.results_panel.set_theme_name(apply_bias_suffix(resolved.stem, self.current_theme_bias()))
        self.recent_dirs.set(LOAD_DIR, resolved.parent)
        self.extract_button.setEnabled(True)
        self.statusBar().showMessage(f"Loaded {resolved.name} ({img.width}×{img.height}) — click Extract")
        return True

    def _on_pick_exclude_toggled(self, checked: bool) -> None:
        if checked and self._pil_image is not None:
            self.image_view.set_picking_mode(True)
            self.pick_exclude_button.setText("Click Image…")
            self.statusBar().showMessage("Click on the image to pick a color to exclude (Esc or right-click to cancel)")
        else:
            self._repick_index = None
            self.image_view.set_picking_mode(False)
            self.pick_exclude_button.setText("Exclude Color")

    def _start_repick_color(self, index: int) -> None:
        self._repick_index = index
        if self.pick_exclude_button.isChecked():
            self.statusBar().showMessage("Click on the image to re-pick color (Esc or right-click to cancel)")
        else:
            self.pick_exclude_button.setChecked(True)

    def _cancel_color_picking(self) -> None:
        self._repick_index = None
        self.pick_exclude_button.setChecked(False)

    def _on_exclude_color_picked(self, rgb: RGB) -> None:
        repick_idx = self._repick_index
        self._repick_index = None
        self.pick_exclude_button.setChecked(False)
        if repick_idx is not None and 0 <= repick_idx < len(self.color_exclusions.rows):
            self.color_exclusions.update_color(repick_idx, rgb)
        else:
            self.color_exclusions.add_exclusion(rgb, DEFAULT_EXCLUSION_THRESHOLD)

    def _clear_color_exclusions(self) -> None:
        self.color_exclusions.clear()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self.pick_exclude_button.isChecked():
            self._cancel_color_picking()
            event.accept()
            return
        super().keyPressEvent(event)

    def _ensure_preview_oklab(self) -> np.ndarray:
        if self._preview_oklab is None:
            assert self._pil_image is not None
            self._preview_oklab = build_preview_oklab(self._pil_image)
        return self._preview_oklab

    def _refresh_mask_preview(self) -> None:
        exclusions = self.color_exclusions.exclusions()
        self.clear_exclusions_button.setVisible(bool(exclusions))
        color_mask: Image.Image | None = None
        if exclusions and self._pil_image is not None:
            lab = self._ensure_preview_oklab()
            keep = keep_mask_from_oklab(lab, exclusions)
            color_mask = Image.fromarray(np.where(keep, np.uint8(255), np.uint8(0)), mode="L")
        fg_mask = self._foreground_mask if self.exclude_background.isChecked() else None
        combined = combine_keep_masks(color_mask, fg_mask)
        self.image_view.show_keep_mask(combined)

        if self.exclude_background.isChecked() and self._foreground_mask is None:
            if self._detecting:
                self.mask_status.setText("Finding subject…")
                self.extract_button.setEnabled(False)
            elif self._foreground_error:
                self.mask_status.setText(f"{self._foreground_error} Uncheck to use the full image.")
                self.extract_button.setEnabled(False)
            return

        if combined is not None and combined.getbbox() is None:
            self.mask_status.setText("All pixels are excluded. Lower a threshold or remove an exclusion.")
            self.extract_button.setEnabled(False)
        else:
            self.mask_status.clear()
            self.extract_button.setEnabled(self._pil_image is not None)

    def _toggle_background(self, checked: bool) -> None:
        if checked and self._foreground_mask is None and self._pil_image is not None:
            self._foreground_error = ""
            if not self._detecting:
                self._detecting = True
                job = _DetectBackground(self._pil_image, self._image_revision)
                job.signals.finished.connect(self._mask_ready)
                self._mask_pool.start(job)
        self._refresh_mask_preview()
        self._on_extraction_input_changed()
        if self.extract_button.isEnabled():
            self.statusBar().showMessage("Click Extract to update the palette")

    @Slot(int, object, str)
    def _mask_ready(self, revision: int, mask: Image.Image | None, error: str) -> None:
        if revision != self._image_revision:
            return
        self._detecting = False
        self._foreground_mask = mask
        self._foreground_error = error if mask is None else ""
        if self.exclude_background.isChecked():
            self._refresh_mask_preview()
            if mask is not None and self.extract_button.isEnabled():
                self.statusBar().showMessage("Click Extract to update the palette")
        recipe, self._pending_recipe = self._pending_recipe, None
        if recipe is not None and self.exclude_background.isChecked():
            if mask is None:
                self.statusBar().showMessage(f"Could not finish opening the recipe: {error}")
                QMessageBox.warning(self, "Open Recipe", f"Could not finish opening the recipe.\n{error}")
            else:
                self._finish_open_recipe(recipe)

    def _on_color_exclusions_changed(self) -> None:
        self._refresh_mask_preview()
        self._on_extraction_input_changed()
        if self.extract_button.isEnabled():
            self.statusBar().showMessage("Click Extract to update the palette")

    def extract_current_image(self) -> None:
        if self._pil_image is None or not self.extract_button.isEnabled():
            return
        config = self.current_extraction_config()
        terminal = config.driver is ExtractionDriver.TERMINAL
        if self._raw_result is not None and (self._raw_result.config.driver is ExtractionDriver.TERMINAL) != terminal:
            self._locked_raw_colors = {}  # a terminal slot and a UI swatch at the same index are unrelated
        self._locked_raw_colors = {
            idx: rgb for idx, rgb in self._locked_raw_colors.items() if 0 <= idx < config.palette_size
        }
        if self._custom_role_by_index is not None and (
            len(self._custom_role_by_index) != config.palette_size or config.driver is not ExtractionDriver.BALANCE
        ):
            # In slot mode every color is chosen for its role, so the slots define the roles.
            self._custom_role_by_index = None

        exclusions = self.color_exclusions.exclusions()
        bg_mask = self._foreground_mask if self.exclude_background.isChecked() else None
        color_mask = build_color_exclusion_mask(self._pil_image, exclusions) if exclusions else None
        keep_mask = combine_keep_masks(bg_mask, color_mask)
        try:
            self._raw_result = run_extraction(
                self._pil_image,
                config,
                locked_colors=self._locked_raw_colors or None,
                keep_mask=keep_mask,
            )
        except ValueError as exc:
            self.mask_status.setText(str(exc))
            self.statusBar().showMessage(str(exc))
            return
        self._extraction_locks = self._locked_raw_colors.copy()
        self._extracted_with_mask = self.exclude_background.isChecked()
        self._extracted_exclusions = list(exclusions)
        self._extracted_inputs = self._extraction_inputs()
        self._refresh_modified_palette()
        name = self._image_path.name if self._image_path is not None else "image"
        lock_note = f" ({len(self._locked_raw_colors)} locked)" if self._locked_raw_colors else ""
        what = "Extracted {} colors" if config.driver is ExtractionDriver.BALANCE else "Filled {} slots"
        self.statusBar().showMessage(f"{what.format(config.palette_size)} from {name}{lock_note}")

    STALE_PREVIEW_MESSAGE = "Settings changed. Click Extract to update the preview."

    def _extraction_inputs(self) -> tuple:
        """Every setting that changes what Extract produces (modifiers and roles do not)."""
        config = self.current_extraction_config()
        return (
            config.palette_size,
            config.weights,
            config.seed,
            config.theme_bias,
            config.driver,
            self.exclude_background.isChecked(),
            tuple(self.color_exclusions.exclusions()),
        )

    def preview_is_stale(self) -> bool:
        """True when the shown palette no longer matches the settings Extract would use."""
        return (
            self._raw_result is not None
            and self._extracted_inputs is not None
            and self._extracted_inputs != self._extraction_inputs()
        )

    def _on_extraction_input_changed(self, *_args: object) -> None:
        if self._raw_result is not None:
            self._refresh_modified_palette()

    def _refresh_modified_palette(self) -> None:
        if self._raw_result is None:
            return
        stale = self.preview_is_stale()
        modified = apply_modifiers(self._raw_result.raw_colors, self.current_modifier_config())
        slot_roles = self._raw_result.roles
        locked = set(self._locked_raw_colors.keys())
        if is_terminal_roles(slot_roles):
            self._current_modified_colors = modified
            self._current_assignment = None  # terminal slots are not UI roles
            if stale:
                self.terminal_preview.clear(self.STALE_PREVIEW_MESSAGE)
            else:
                self.terminal_preview.set_palette(modified, slot_roles)  # type: ignore[arg-type]
            self.scene_stack.setCurrentWidget(self.terminal_preview)
            self._scene_box.setTitle("Terminal Preview")
            self.results_panel.set_palette(modified, None, locked_indices=locked, fixed_roles=slot_roles)
            return
        self.scene_stack.setCurrentWidget(self.example_scene)
        self._scene_box.setTitle("Example Scene")
        if self._custom_role_by_index is not None and len(self._custom_role_by_index) == len(modified):
            assignment = build_theme_assignment(modified, self._custom_role_by_index)
        elif slot_roles is not None and len(slot_roles) == len(modified):
            assignment = build_theme_assignment(modified, list(slot_roles))
        else:
            assignment = assign_theme_roles(modified, theme_bias=self.current_theme_bias())

        self._current_modified_colors = modified
        self._current_assignment = assignment
        if stale:
            self.example_scene.clear(self.STALE_PREVIEW_MESSAGE)
        else:
            self.example_scene.set_palette(modified, assignment)
        self.results_panel.set_palette(
            modified,
            assignment,
            locked_indices=set(self._locked_raw_colors.keys()),
        )

    def _on_lock_toggled(self, index: int, locked: bool) -> None:
        if self._raw_result is None or not (0 <= index < len(self._raw_result.raw_colors)):
            return
        if locked:
            self._locked_raw_colors[index] = self._raw_result.raw_colors[index]
            self.statusBar().showMessage(f"Locked swatch {index + 1}", 2500)
        else:
            self._locked_raw_colors.pop(index, None)
            self.statusBar().showMessage(f"Unlocked swatch {index + 1}", 2500)

    def _on_role_change_requested(self, index: int, new_role: str) -> None:
        if self._current_assignment is None or not self._current_modified_colors:
            return
        updated = swap_theme_role(self._current_assignment, self._current_modified_colors, index, new_role)
        if updated is self._current_assignment:
            return
        self._custom_role_by_index = list(updated.role_by_index)
        self._current_assignment = updated
        if not self.preview_is_stale():
            self.example_scene.set_palette(self._current_modified_colors, updated)
        self.results_panel.set_palette(
            self._current_modified_colors,
            updated,
            locked_indices=set(self._locked_raw_colors.keys()),
        )
        self.statusBar().showMessage(f"Assigned swatch {index + 1} to {new_role}", 2500)

    def _on_auto_roles_requested(self) -> None:
        self._custom_role_by_index = None
        if self._raw_result is not None:
            self._refresh_modified_palette()
            self.statusBar().showMessage("Restored automatic semantic roles", 2500)

    def reset_settings(self) -> None:
        self._pending_recipe = None
        self._seed = 42
        self._cancel_color_picking()
        self.color_exclusions.clear()
        self.exclude_background.setChecked(False)
        self._refresh_mask_preview()
        self.color_count_spin.setValue(4)
        self.ternary_picker.set_weights(DistributionWeights.BALANCED, emit_signal=False)
        self.set_theme_bias(ThemeBias.OFF)
        self.set_driver(ExtractionDriver.BALANCE)
        self._set_modifier_sliders(ModifierConfig())
        self._locked_raw_colors.clear()
        self._custom_role_by_index = None
        if self._image_path is not None:
            self.results_panel.set_theme_name(apply_bias_suffix(self._image_path.stem, self.current_theme_bias()))
        if self._raw_result is not None:
            self._refresh_modified_palette()
        self.statusBar().showMessage("Reset extraction settings, locks, roles, and modifiers to defaults")

    def current_recipe(self) -> Recipe | None:
        """The displayed export as a recipe: settings at extraction time plus current roles,
        modifiers, name, format, and export path. CLI Command and Save Recipe both use it."""
        if self._raw_result is None:
            return None
        config = self._raw_result.config
        panel = self.results_panel
        fmt = next(key for key, value in FORMAT_KEYS.items() if value == panel.selected_format())
        common = dict(
            destination=Path(panel.default_export_path()),
            num_colors=config.num_colors,
            seed=config.seed,
            theme_bias=config.theme_bias,
            weights=config.weights,
            driver=config.driver,
            modifiers=self.current_modifier_config(),
            roles=tuple(panel.current_roles),
            theme_name=panel.theme_name or "theme",
            format=fmt,
        )
        if self._image_path is None:
            return Recipe(palette=tuple(self._raw_result.raw_colors), **common)
        return Recipe(
            source=self._image_path,
            exclude_background=self._extracted_with_mask,
            exclude_colors=tuple(self._extracted_exclusions),
            locks=tuple(sorted(self._extraction_locks.items())),
            **common,
        )

    def cli_command(self) -> str:
        """Describe the displayed export, including the settings used at extraction time."""
        recipe = self.current_recipe()
        if recipe is None:
            return ""
        args = ["imagethemeextractor.cli", *recipe_cli_args(recipe, _format_cli_path)]
        if os.name == "nt":
            return args[0] + " " + " ".join("'" + arg.replace("'", "''") + "'" for arg in args[1:])
        return shlex.join(args)

    def _prompt_save_recipe(self) -> None:
        if self._raw_result is None:
            return
        folder = self.default_export_dir() or Path.home()
        start = folder / default_recipe_filename(self.results_panel.theme_name)
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Recipe", str(start), "Recipe Files (*.recipe.json *.json);;All Files (*)"
        )
        if not file_path:
            return
        try:
            self.save_recipe_to(file_path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Save Recipe Failed", str(exc))

    def save_recipe_to(self, path: str | Path) -> Path:
        recipe = self.current_recipe()
        if recipe is None:
            raise ValueError("Extract a palette before saving a recipe")
        recipe = dataclasses.replace(
            recipe,
            result_colors=tuple(
                zip(self.results_panel.current_roles, (rgb_to_hex(c) for c in self.results_panel.current_colors))
            ),
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        saved = save_recipe(recipe, path)
        self.recent_dirs.set(EXPORT_DIR, saved.parent)
        self.statusBar().showMessage(f"Saved recipe {saved.name}", 3000)
        return saved

    def _open_recipe_dialog(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Recipe",
            str(self.default_open_dir()),
            "Recipe Files (*.recipe.json *.json);;All Files (*)",
        )
        if file_path:
            self.open_recipe(file_path)

    def _locate_missing_image(self, missing: Path) -> Path | None:
        answer = QMessageBox.question(
            self,
            "Image Not Found",
            f"The recipe's image was not found:\n{missing}\n\nLocate it?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return None
        start = missing.parent
        while not start.is_dir() and start != start.parent:
            start = start.parent
        if not start.is_dir():
            start = self.default_open_dir()
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            f"Locate {missing.name}",
            str(start),
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tiff *.tif *.gif)",
        )
        return Path(file_path) if file_path else None

    def _unload_image(self) -> None:
        self._image_path = None
        self._pil_image = None
        self._image_revision += 1
        self._seed = 42
        self._pending_recipe = None
        self._mask_pool.clear()
        self._detecting = False
        self._foreground_mask = None
        self._foreground_error = ""
        self._preview_oklab = None
        self._extracted_with_mask = False
        self._extracted_exclusions = []
        self._extraction_locks = {}
        self._cancel_color_picking()
        self.color_exclusions.clear()
        self.exclude_background.blockSignals(True)
        self.exclude_background.setChecked(False)
        self.exclude_background.blockSignals(False)
        self.exclude_background.setEnabled(False)
        self.pick_exclude_button.setEnabled(False)
        self.clear_exclusions_button.setVisible(False)
        self.mask_status.clear()
        self._raw_result = None
        self._locked_raw_colors.clear()
        self._custom_role_by_index = None
        self._current_assignment = None
        self._current_modified_colors = []
        self.image_view.clear()
        self.example_scene.clear()
        self.terminal_preview.clear()
        self.scene_stack.setCurrentWidget(self.example_scene)
        self._scene_box.setTitle("Example Scene")
        self.results_panel.clear()
        self.extract_button.setEnabled(False)

    def open_recipe(self, path: str | Path) -> bool:
        """Restore a recipe: image or palette, controls, extraction, roles, name, format, export path."""
        recipe_path = Path(path)
        try:
            recipe = load_recipe(recipe_path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Open Recipe Failed", f"Could not open {recipe_path.name}:\n{exc}")
            return False

        if recipe.source is not None:
            source = recipe.source
            if not source.is_file():
                located = self._locate_missing_image(source)
                if located is None:
                    self.statusBar().showMessage(f"Recipe image not found: {source}")
                    return False
                recipe = dataclasses.replace(recipe, source=located)
            if not self.load_image(recipe.source):
                return False
        else:
            self._unload_image()

        self.color_count_spin.setValue(recipe.num_colors)
        self.ternary_picker.set_weights(recipe.weights, emit_signal=False)
        self.set_theme_bias(recipe.theme_bias)
        self.set_driver(recipe.driver)
        self._seed = recipe.seed
        self._set_modifier_sliders(recipe.modifiers)
        self.color_exclusions.clear()
        for exclusion in recipe.exclude_colors:
            self.color_exclusions.add_exclusion(exclusion.color, exclusion.threshold)
        self._locked_raw_colors = recipe.lock_map
        self._custom_role_by_index = None

        if recipe.source is not None:
            self.exclude_background.setChecked(recipe.exclude_background)
            if self._detecting:
                self._pending_recipe = recipe
                self.statusBar().showMessage(
                    "Finding subject… the recipe finishes opening when detection completes"
                )
                return True
        return self._finish_open_recipe(recipe)

    def _finish_open_recipe(self, recipe: Recipe) -> bool:
        if recipe.source is not None:
            self.extract_current_image()
            if self._raw_result is None:
                message = self.mask_status.text() or "Extraction failed."
                self.statusBar().showMessage(f"Could not extract the recipe's palette: {message}")
                QMessageBox.warning(self, "Open Recipe", f"Could not extract the recipe's palette.\n{message}")
                return False
        else:
            assert recipe.palette is not None
            self._raw_result = PaletteResult(
                raw_colors=list(recipe.palette),
                prominences=[0.0] * len(recipe.palette),
                config=recipe.extraction_config,
                roles=TERMINAL_ROLES if recipe.driver is ExtractionDriver.TERMINAL else None,
            )
            self._extracted_inputs = None
            self._extraction_locks = {}
            self._extracted_with_mask = False
            self._extracted_exclusions = []
            self._refresh_modified_palette()

        # Keep automatic roles when they already match, so a later Bias click still reassigns them.
        if (
            recipe.roles is not None
            and self._current_assignment is not None
            and list(recipe.roles) != list(self._current_assignment.role_by_index)
        ):
            self._custom_role_by_index = list(recipe.roles)
            self._refresh_modified_palette()

        panel = self.results_panel
        if recipe.format is not None:
            panel.set_selected_format(FORMAT_KEYS[recipe.format])
        # The stored name is used exactly; it is set after the bias and image so nothing rewrites it.
        panel.set_theme_name(recipe.effective_theme_name())
        panel.set_export_path_override(recipe.destination)
        self.statusBar().showMessage(f"Opened recipe ({recipe.num_colors} colors)", 3000)
        return True

    def show_cli_command(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("CLI Command")
        dialog.resize(640, 230)
        layout = QVBoxLayout(dialog)
        text = QPlainTextEdit(self.cli_command())
        text.setReadOnly(True)
        layout.addWidget(text)
        actions = QHBoxLayout()
        actions.addStretch()
        copy = QPushButton("Copy")
        def copy_command():
            QApplication.clipboard().setText(text.toPlainText())
            copy.setText("Copied")
        copy.clicked.connect(copy_command)
        actions.addWidget(copy)
        close = QPushButton("Close")
        close.clicked.connect(dialog.accept)
        actions.addWidget(close)
        layout.addLayout(actions)
        dialog.exec()

    def _on_color_copied(self, hex_code: str) -> None:
        self.statusBar().showMessage(f"Copied {hex_code} to clipboard", 3000)

    def _on_palette_copied(self, _text: str, fmt: ExportFormat) -> None:
        self.statusBar().showMessage(f"Copied palette as {fmt.value} to clipboard", 3000)

    def _on_palette_exported(self, saved_path: str, fmt: ExportFormat) -> None:
        self.recent_dirs.set(EXPORT_DIR, Path(saved_path).parent)
        self.statusBar().showMessage(f"Exported {fmt.value} to {Path(saved_path).name}", 3000)
