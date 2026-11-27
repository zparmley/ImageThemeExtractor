"""Main 2x2 desktop window for ImageThemeExtractor."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from imagethemeextractor.core.exporters import ExportFormat
from imagethemeextractor.core.extractor import extract_palette
from imagethemeextractor.core.models import (
    DistributionWeights,
    ExtractionConfig,
    ModifierConfig,
    PaletteResult,
)
from imagethemeextractor.core.modifiers import apply_modifiers
from imagethemeextractor.core.theme_roles import assign_theme_roles
from imagethemeextractor.ui.widgets.example_scene import ExampleSceneWidget
from imagethemeextractor.ui.widgets.image_view import ImageViewWidget
from imagethemeextractor.ui.widgets.results_panel import ResultsPanelWidget
from imagethemeextractor.ui.widgets.ternary_picker import TernaryPickerWidget


class MainWindow(QMainWindow):
    """Primary ImageThemeExtractor application window."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ImageThemeExtractor")
        self.resize(1040, 700)

        self._image_path: Path | None = None
        self._pil_image: Image.Image | None = None
        self._raw_result: PaletteResult | None = None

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
        self.results_panel.paletteExported.connect(self._on_palette_exported)
        results_layout.addWidget(self.results_panel)
        grid.addWidget(results_box, 1, 1)

        self.statusBar().showMessage("Ready — load a photograph to begin")

    def _build_settings_group(self) -> QGroupBox:
        box = QGroupBox("Extract Settings")
        root = QVBoxLayout(box)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        # Middle split: Ternary picker (left) + Color count & 4 modifiers (right)
        body = QHBoxLayout()
        body.setSpacing(12)

        self.ternary_picker = TernaryPickerWidget()
        body.addWidget(self.ternary_picker, stretch=5)

        controls_col = QVBoxLayout()
        controls_col.setSpacing(7)

        # Number of colors [2..8]
        count_row = QHBoxLayout()
        count_row.setSpacing(6)
        count_lbl = QLabel("Colors")
        count_lbl.setMinimumWidth(68)
        self.color_count_slider = QSlider(Qt.Orientation.Horizontal)
        self.color_count_slider.setRange(2, 8)
        self.color_count_slider.setValue(4)
        self.color_count_spin = QSpinBox()
        self.color_count_spin.setRange(2, 8)
        self.color_count_spin.setValue(4)
        self.color_count_slider.valueChanged.connect(self.color_count_spin.setValue)
        self.color_count_spin.valueChanged.connect(self.color_count_slider.setValue)
        count_row.addWidget(count_lbl)
        count_row.addWidget(self.color_count_slider, stretch=1)
        count_row.addWidget(self.color_count_spin)
        controls_col.addLayout(count_row)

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

    def current_extraction_config(self) -> ExtractionConfig:
        return ExtractionConfig(
            num_colors=int(self.color_count_spin.value()),
            weights=self.ternary_picker.weights,
        )

    def current_modifier_config(self) -> ModifierConfig:
        return ModifierConfig(
            warmth=self.modifier_sliders["warmth"].value() / 100.0,
            saturation=self.modifier_sliders["saturation"].value() / 100.0,
            lightness=self.modifier_sliders["lightness"].value() / 100.0,
            depth=self.modifier_sliders["depth"].value() / 100.0,
        )

    def _open_file_dialog(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Photograph",
            "",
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
        self.image_view.set_pil_image(img)
        self.example_scene.clear()
        self.results_panel.clear()
        self.extract_button.setEnabled(True)
        self.statusBar().showMessage(f"Loaded {resolved.name} ({img.width}×{img.height}) — click Extract")
        return True

    def extract_current_image(self) -> None:
        if self._pil_image is None:
            return
        config = self.current_extraction_config()
        self._raw_result = extract_palette(self._pil_image, config)
        self._refresh_modified_palette()
        name = self._image_path.name if self._image_path is not None else "image"
        self.statusBar().showMessage(f"Extracted {config.num_colors} colors from {name}")

    def _refresh_modified_palette(self) -> None:
        if self._raw_result is None:
            return
        modified = apply_modifiers(self._raw_result.raw_colors, self.current_modifier_config())
        assignment = assign_theme_roles(modified)
        self.example_scene.set_palette(modified, assignment)
        self.results_panel.set_palette(modified, assignment)

    def reset_settings(self) -> None:
        self.color_count_spin.setValue(4)
        self.ternary_picker.set_weights(DistributionWeights.BALANCED, emit_signal=False)
        for slider in self.modifier_sliders.values():
            slider.blockSignals(True)
            slider.setValue(0)
            slider.blockSignals(False)
        for lbl in self._modifier_labels.values():
            lbl.setText("0")
        if self._raw_result is not None:
            self._refresh_modified_palette()
        self.statusBar().showMessage("Reset extraction settings and modifiers to defaults")

    def _on_color_copied(self, hex_code: str) -> None:
        self.statusBar().showMessage(f"Copied {hex_code} to clipboard", 3000)

    def _on_palette_exported(self, _text: str, fmt: ExportFormat) -> None:
        self.statusBar().showMessage(f"Copied palette as {fmt.value} to clipboard", 3000)
