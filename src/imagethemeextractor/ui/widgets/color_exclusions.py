"""Widgets for managing multiple color exclusions and per-color thresholds."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from imagethemeextractor.core.color_space import contrasting_bw, rgb_to_hex
from imagethemeextractor.core.models import (
    DEFAULT_EXCLUSION_THRESHOLD,
    RGB,
    ColorExclusion,
)


class ColorExclusionRowWidget(QFrame):
    """Single color exclusion row with swatch repick button, threshold slider, and remove button."""

    thresholdChanged = Signal(float)
    removeRequested = Signal()
    repickRequested = Signal()

    def __init__(
        self,
        color: RGB,
        threshold: float = DEFAULT_EXCLUSION_THRESHOLD,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._color: RGB = (int(color[0]), int(color[1]), int(color[2]))
        pct = max(0, min(100, round(float(threshold) * 100)))

        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "ColorExclusionRowWidget { background-color: #FFFFFF; border: 1px solid #D5DAE2; border-radius: 5px; }"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(6)

        self.swatch_button = QPushButton()
        self.swatch_button.setFixedSize(22, 22)
        self.swatch_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.swatch_button.setToolTip("Click to re-pick color")
        self.swatch_button.clicked.connect(self.repickRequested)
        layout.addWidget(self.swatch_button)

        self.hex_label = QLabel()
        self.hex_label.setMinimumWidth(60)
        self.hex_label.setStyleSheet("font-family: Menlo, Monaco, monospace; font-size: 11px; color: #2D3440;")
        layout.addWidget(self.hex_label)

        self.threshold_slider = QSlider(Qt.Orientation.Horizontal)
        self.threshold_slider.setRange(0, 100)
        self.threshold_slider.setSingleStep(1)
        self.threshold_slider.setValue(pct)
        self.threshold_slider.setToolTip("Color exclusion threshold (0–100%)")
        layout.addWidget(self.threshold_slider, stretch=1)

        self.threshold_label = QLabel(f"{pct}%")
        self.threshold_label.setMinimumWidth(34)
        self.threshold_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.threshold_label.setStyleSheet("font-family: Menlo, Monaco, monospace; font-size: 11px; color: #525B69;")
        layout.addWidget(self.threshold_label)

        self.remove_button = QPushButton("×")
        self.remove_button.setFixedSize(24, 22)
        self.remove_button.setToolTip("Remove color exclusion")
        self.remove_button.setStyleSheet("QPushButton { padding: 0px; font-weight: 600; }")
        self.remove_button.clicked.connect(self.removeRequested)
        layout.addWidget(self.remove_button)

        self.threshold_slider.valueChanged.connect(self._on_slider_changed)
        self.set_color(self._color)

    def _on_slider_changed(self, value: int) -> None:
        self.threshold_label.setText(f"{value}%")
        self.thresholdChanged.emit(value / 100.0)

    def exclusion(self) -> ColorExclusion:
        return ColorExclusion(color=self._color, threshold=self.threshold_slider.value() / 100.0)

    def set_color(self, color: RGB) -> None:
        self._color = (int(color[0]), int(color[1]), int(color[2]))
        hex_code = rgb_to_hex(self._color)
        border_hex = rgb_to_hex(contrasting_bw(self._color))
        self.swatch_button.setStyleSheet(
            f"QPushButton {{ background-color: {hex_code}; border: 1px solid {border_hex}; "
            "border-radius: 4px; padding: 0px; }}"
        )
        self.hex_label.setText(hex_code)

    def set_threshold(self, threshold: float) -> None:
        pct = max(0, min(100, round(float(threshold) * 100)))
        self.threshold_slider.blockSignals(True)
        self.threshold_slider.setValue(pct)
        self.threshold_slider.blockSignals(False)
        self.threshold_label.setText(f"{pct}%")


class ColorExclusionListWidget(QScrollArea):
    """Scrollable list of ColorExclusionRowWidget items."""

    exclusionsChanged = Signal()
    repickRequested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMaximumHeight(128)
        self.setVisible(False)

        container = QWidget()
        self._layout = QVBoxLayout(container)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(4)
        self._layout.addStretch(1)
        self.setWidget(container)

        self._rows: list[ColorExclusionRowWidget] = []

    @property
    def rows(self) -> list[ColorExclusionRowWidget]:
        return list(self._rows)

    def exclusions(self) -> list[ColorExclusion]:
        return [row.exclusion() for row in self._rows]

    def add_exclusion(
        self,
        color: RGB,
        threshold: float = DEFAULT_EXCLUSION_THRESHOLD,
    ) -> ColorExclusionRowWidget:
        row = ColorExclusionRowWidget(color, threshold, parent=self.widget())
        row.thresholdChanged.connect(lambda _val: self.exclusionsChanged.emit())
        row.removeRequested.connect(lambda r=row: self._remove_row(r))
        row.repickRequested.connect(lambda r=row: self._emit_repick(r))
        self._layout.insertWidget(len(self._rows), row)
        self._rows.append(row)
        self.setVisible(True)
        self.exclusionsChanged.emit()
        return row

    def update_color(self, index: int, color: RGB) -> None:
        self._rows[index].set_color(color)
        self.exclusionsChanged.emit()

    def _emit_repick(self, row: ColorExclusionRowWidget) -> None:
        if row in self._rows:
            self.repickRequested.emit(self._rows.index(row))

    def _remove_row(self, row: ColorExclusionRowWidget) -> None:
        if row not in self._rows:
            return
        self._rows.remove(row)
        self._layout.removeWidget(row)
        row.deleteLater()
        self.setVisible(bool(self._rows))
        self.exclusionsChanged.emit()

    def remove_at(self, index: int) -> None:
        if 0 <= index < len(self._rows):
            self._remove_row(self._rows[index])

    def clear(self) -> None:
        if not self._rows:
            self.setVisible(False)
            return
        for row in self._rows:
            self._layout.removeWidget(row)
            row.deleteLater()
        self._rows.clear()
        self.setVisible(False)
        self.exclusionsChanged.emit()
