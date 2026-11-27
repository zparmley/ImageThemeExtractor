"""Extract Results panel displaying swatch cards and clipboard export controls."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from imagethemeextractor.core.color_space import rgb_to_hex
from imagethemeextractor.core.exporters import ExportFormat, export_palette
from imagethemeextractor.core.models import RGB, ThemeAssignment


class ColorCardWidget(QFrame):
    """Single swatch card showing color chip on left and RGB/Hex/Role on right."""

    clicked = Signal(str)

    def __init__(self, rgb: RGB, role: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rgb = rgb
        self._hex = rgb_to_hex(rgb)
        self.setObjectName("colorCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Click to copy {self._hex}")
        self.setStyleSheet(
            "QFrame#colorCard { background-color: #FFFFFF; border: 1px solid #D5DAE2; border-radius: 6px; }"
            "QFrame#colorCard:hover { border: 1px solid #8A96A8; }"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 10, 6)
        layout.setSpacing(10)

        swatch = QFrame()
        swatch.setFixedSize(48, 32)
        qcol = QColor(*rgb)
        swatch.setStyleSheet(
            f"background-color: {qcol.name()}; border: 1px solid rgba(0, 0, 0, 0.16); border-radius: 4px;"
        )
        layout.addWidget(swatch)

        info_col = QVBoxLayout()
        info_col.setSpacing(1)
        rgb_label = QLabel(f"rgb({rgb[0]}, {rgb[1]}, {rgb[2]})")
        rgb_label.setStyleSheet("font-family: Menlo, Monaco, monospace; font-size: 11.5px; color: #1F242D; border: none;")
        hex_label = QLabel(self._hex)
        hex_label.setStyleSheet("font-family: Menlo, Monaco, monospace; font-size: 10.5px; color: #646D7A; border: none;")
        info_col.addWidget(rgb_label)
        info_col.addWidget(hex_label)
        layout.addLayout(info_col, stretch=1)

        if role:
            role_pill = QLabel(role)
            role_pill.setStyleSheet(
                "background-color: #EEF1F6; color: #4A5362; border-radius: 9px; "
                "padding: 2px 8px; font-size: 10px; font-weight: 600; border: none;"
            )
            layout.addWidget(role_pill)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            clipboard = QGuiApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(self._hex)
            self.clicked.emit(self._hex)
            event.accept()
            return
        super().mousePressEvent(event)


class ResultsPanelWidget(QWidget):
    """Scrollable swatch list and export dropdown + clipboard button."""

    colorCopied = Signal(str)
    paletteExported = Signal(str, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._colors: list[RGB] = []
        self._cards: list[ColorCardWidget] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._list_container = QWidget()
        self._list_layout = QVBoxLayout(self._list_container)
        self._list_layout.setContentsMargins(2, 2, 2, 2)
        self._list_layout.setSpacing(6)

        self._empty_label = QLabel("No colors extracted yet.\nLoad a photo and click Extract.")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: #737A86;")
        self._list_layout.addWidget(self._empty_label)
        self._list_layout.addStretch(1)

        self._scroll.setWidget(self._list_container)
        layout.addWidget(self._scroll, stretch=1)

        # Bottom-right export bar
        export_bar = QHBoxLayout()
        export_bar.setSpacing(8)
        export_bar.addStretch(1)

        self.export_combo = QComboBox()
        for fmt in ExportFormat:
            self.export_combo.addItem(fmt.value, fmt)
        self.export_combo.setEnabled(False)
        export_bar.addWidget(self.export_combo)

        self.export_button = QPushButton("Export")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_to_clipboard)
        export_bar.addWidget(self.export_button)

        layout.addLayout(export_bar)

    @property
    def cards(self) -> list[ColorCardWidget]:
        return list(self._cards)

    @property
    def current_colors(self) -> list[RGB]:
        return list(self._colors)

    def selected_format(self) -> ExportFormat:
        fmt = self.export_combo.currentData()
        return fmt if isinstance(fmt, ExportFormat) else ExportFormat.JSON_RGB

    def set_palette(self, colors: Sequence[RGB], assignment: ThemeAssignment | None = None) -> None:
        self._clear_cards()
        self._colors = list(colors)

        if not self._colors:
            self._empty_label.show()
            self.export_combo.setEnabled(False)
            self.export_button.setEnabled(False)
            return

        self._empty_label.hide()
        roles = assignment.role_by_index if assignment is not None else [""] * len(self._colors)

        # Insert before the trailing stretch
        insert_pos = max(0, self._list_layout.count() - 1)
        for idx, rgb in enumerate(self._colors):
            role = roles[idx] if idx < len(roles) else ""
            card = ColorCardWidget(rgb, role=role)
            card.clicked.connect(self.colorCopied.emit)
            self._list_layout.insertWidget(insert_pos + idx, card)
            self._cards.append(card)

        self.export_combo.setEnabled(True)
        self.export_button.setEnabled(True)

    def clear(self) -> None:
        self.set_palette([], None)

    def _clear_cards(self) -> None:
        for card in self._cards:
            self._list_layout.removeWidget(card)
            card.deleteLater()
        self._cards.clear()

    def export_to_clipboard(self) -> str:
        if not self._colors:
            return ""
        fmt = self.selected_format()
        text = export_palette(self._colors, fmt)
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
        self.export_button.setText("Copied!")
        QTimer.singleShot(1400, lambda: self.export_button.setText("Export"))
        self.paletteExported.emit(text, fmt)
        return text
