"""Main 2x2 desktop window for ImageThemeExtractor."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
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
from imagethemeextractor.core.exporters import ExportFormat
from imagethemeextractor.core.extractor import extract_palette
from imagethemeextractor.core.models import (
    MAX_COLORS,
    MIN_COLORS,
    RGB,
    DistributionWeights,
    ExtractionConfig,
    ModifierConfig,
    PaletteResult,
    ThemeAssignment,
    ThemeBias,
)
from imagethemeextractor.core.modifiers import apply_modifiers
from imagethemeextractor.core.presets import PresetStore, ThemePreset
from imagethemeextractor.core.recent_dirs import EXPORT_DIR, LOAD_DIR, RecentDirs
from imagethemeextractor.core.theme_roles import (
    assign_theme_roles,
    build_theme_assignment,
    swap_theme_role,
)
from imagethemeextractor.ui.widgets.example_scene import ExampleSceneWidget
from imagethemeextractor.ui.widgets.image_view import ImageViewWidget
from imagethemeextractor.ui.widgets.results_panel import ResultsPanelWidget
from imagethemeextractor.ui.widgets.ternary_picker import TernaryPickerWidget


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
        self._raw_result: PaletteResult | None = None
        self._locked_raw_colors: dict[int, RGB] = {}
        self._custom_role_by_index: list[str] | None = None
        self._current_assignment: ThemeAssignment | None = None
        self._current_modified_colors: list[RGB] = []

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
        scene_layout.addWidget(self.example_scene)
        grid.addWidget(scene_box, 0, 1)

        # 3. Bottom-Left: Image View
        image_box = QGroupBox("Image View")
        image_layout = QVBoxLayout(image_box)
        image_layout.setContentsMargins(10, 10, 10, 10)
        self.image_view = ImageViewWidget()
        self.image_view.imageDropped.connect(self.load_image)
        image_layout.addWidget(self.image_view)
        grid.addWidget(image_box, 1, 0)

        # 4. Bottom-Right: Extract Results
        results_box = QGroupBox("Extract Results")
        results_layout = QVBoxLayout(results_box)
        results_layout.setContentsMargins(10, 10, 10, 10)
        self.results_panel = ResultsPanelWidget()
        self.results_panel.colorCopied.connect(self._on_color_copied)
        self.results_panel.paletteCopied.connect(self._on_palette_copied)
        self.results_panel.paletteExported.connect(self._on_palette_exported)
        self.results_panel.lockToggled.connect(self._on_lock_toggled)
        self.results_panel.roleChangeRequested.connect(self._on_role_change_requested)
        self.results_panel.autoRolesRequested.connect(self._on_auto_roles_requested)
        self.results_panel.themeNameChanged.connect(self.example_scene.set_title)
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

        self.reset_button = QPushButton("Reset")
        self.reset_button.clicked.connect(self.reset_settings)

        self.extract_button = QPushButton("Extract")
        self.extract_button.setObjectName("primaryButton")
        self.extract_button.setEnabled(False)
        self.extract_button.clicked.connect(self.extract_current_image)

        btn_row.addWidget(self.load_button)
        btn_row.addStretch(1)
        btn_row.addWidget(self.reset_button)
        btn_row.addStretch(1)
        btn_row.addWidget(self.extract_button)
        root.addLayout(btn_row)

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

    def _on_bias_changed(self, _button: QPushButton) -> None:
        self._custom_role_by_index = None
        if self._raw_result is not None:
            self._refresh_modified_palette()

    def current_extraction_config(self) -> ExtractionConfig:
        return ExtractionConfig(
            num_colors=int(self.color_count_spin.value()),
            weights=self.ternary_picker.weights,
            theme_bias=self.current_theme_bias(),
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
        self._set_modifier_sliders(preset.modifiers)
        self._locked_raw_colors.clear()
        self._custom_role_by_index = (
            list(preset.role_by_index)
            if preset.role_by_index and len(preset.role_by_index) == preset.extraction.num_colors
            else None
        )

        if self._pil_image is not None:
            self.extract_current_image()
            self.statusBar().showMessage(f"Applied preset '{preset.name}' to loaded image", 3000)
            return True

        if preset.colors is not None:
            self._raw_result = PaletteResult(
                raw_colors=list(preset.colors),
                prominences=[0.0] * len(preset.colors),
                config=preset.extraction,
            )
            self.results_panel.set_theme_name(preset.name)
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
                img = opened.copy()
        except Exception as exc:
            QMessageBox.warning(self, "Could Not Open Image", f"Failed to load {resolved.name}:\n{exc}")
            return False

        self._image_path = resolved
        self._pil_image = img
        self._raw_result = None
        self._locked_raw_colors.clear()
        self._custom_role_by_index = None
        self._current_assignment = None
        self._current_modified_colors = []
        self.image_view.set_pil_image(img)
        self.example_scene.clear()
        self.results_panel.clear()
        self.results_panel.set_theme_name(resolved.stem)
        self.recent_dirs.set(LOAD_DIR, resolved.parent)
        self.extract_button.setEnabled(True)
        self.statusBar().showMessage(f"Loaded {resolved.name} ({img.width}×{img.height}) — click Extract")
        return True

    def extract_current_image(self) -> None:
        if self._pil_image is None:
            return
        config = self.current_extraction_config()
        self._locked_raw_colors = {
            idx: rgb for idx, rgb in self._locked_raw_colors.items() if 0 <= idx < config.num_colors
        }
        if self._custom_role_by_index is not None and len(self._custom_role_by_index) != config.num_colors:
            self._custom_role_by_index = None

        self._raw_result = extract_palette(
            self._pil_image,
            config,
            locked_colors=self._locked_raw_colors or None,
        )
        self._refresh_modified_palette()
        name = self._image_path.name if self._image_path is not None else "image"
        lock_note = f" ({len(self._locked_raw_colors)} locked)" if self._locked_raw_colors else ""
        self.statusBar().showMessage(f"Extracted {config.num_colors} colors from {name}{lock_note}")

    def _refresh_modified_palette(self) -> None:
        if self._raw_result is None:
            return
        modified = apply_modifiers(self._raw_result.raw_colors, self.current_modifier_config())
        if self._custom_role_by_index is not None and len(self._custom_role_by_index) == len(modified):
            assignment = build_theme_assignment(modified, self._custom_role_by_index)
        else:
            assignment = assign_theme_roles(modified, theme_bias=self.current_theme_bias())

        self._current_modified_colors = modified
        self._current_assignment = assignment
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
        self.color_count_spin.setValue(4)
        self.ternary_picker.set_weights(DistributionWeights.BALANCED, emit_signal=False)
        self.set_theme_bias(ThemeBias.OFF)
        self._set_modifier_sliders(ModifierConfig())
        self._locked_raw_colors.clear()
        self._custom_role_by_index = None
        if self._image_path is not None:
            self.results_panel.set_theme_name(self._image_path.stem)
        if self._raw_result is not None:
            self._refresh_modified_palette()
        self.statusBar().showMessage("Reset extraction settings, locks, roles, and modifiers to defaults")

    def _on_color_copied(self, hex_code: str) -> None:
        self.statusBar().showMessage(f"Copied {hex_code} to clipboard", 3000)

    def _on_palette_copied(self, _text: str, fmt: ExportFormat) -> None:
        self.statusBar().showMessage(f"Copied palette as {fmt.value} to clipboard", 3000)

    def _on_palette_exported(self, saved_path: str, fmt: ExportFormat) -> None:
        self.recent_dirs.set(EXPORT_DIR, Path(saved_path).parent)
        self.statusBar().showMessage(f"Exported {fmt.value} to {Path(saved_path).name}", 3000)
