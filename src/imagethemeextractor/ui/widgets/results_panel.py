"""Extract Results panel displaying swatch cards, lock/role controls, and export controls."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Sequence

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from imagethemeextractor.core.color_space import rgb_to_hex
from imagethemeextractor.core.exporters import (
    ExportFormat,
    default_export_filename,
    export_file_filter,
    export_palette,
)
from imagethemeextractor.core.models import MAX_COLORS, MIN_COLORS, RGB, ThemeAssignment
from imagethemeextractor.core.theme_roles import active_roles_for_count


class ColorCardWidget(QFrame):
    """Single swatch card with click-to-copy, semantic role selector, and lock button."""

    clicked = Signal(str)
    lockToggled = Signal(int, bool)
    roleChangeRequested = Signal(int, str)

    def __init__(
        self,
        index: int,
        rgb: RGB,
        role: str = "",
        available_roles: Sequence[str] = (),
        locked: bool = False,
        parent: QWidget | None = None,
        role_fixed: bool = False,
    ) -> None:
        super().__init__(parent)
        self._index = index
        self._rgb = rgb
        self._hex = rgb_to_hex(rgb)
        self.setObjectName("colorCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Click swatch or code to copy {self._hex}")
        self._apply_card_style(locked)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)

        swatch = QFrame()
        swatch.setFixedSize(44, 30)
        qcol = QColor(*rgb)
        swatch.setStyleSheet(
            f"background-color: {qcol.name()}; border: 1px solid rgba(0, 0, 0, 0.16); border-radius: 4px;"
        )
        layout.addWidget(swatch)

        info_col = QVBoxLayout()
        info_col.setSpacing(1)
        rgb_label = QLabel(f"rgb({rgb[0]}, {rgb[1]}, {rgb[2]})")
        rgb_label.setStyleSheet(
            "font-family: Menlo, Monaco, monospace; font-size: 11px; color: #1F242D; border: none; background: transparent;"
        )
        hex_label = QLabel(self._hex)
        hex_label.setStyleSheet(
            "font-family: Menlo, Monaco, monospace; font-size: 10px; color: #646D7A; border: none; background: transparent;"
        )
        info_col.addWidget(rgb_label)
        info_col.addWidget(hex_label)
        layout.addLayout(info_col, stretch=1)

        self.role_combo = QComboBox()
        self.role_combo.setMinimumWidth(98)
        self.role_combo.setToolTip("Reassign semantic role (swaps with current holder)")
        roles = list(available_roles) if available_roles else ([role] if role else [])
        self.role_combo.blockSignals(True)
        for item in roles:
            self.role_combo.addItem(item)
        if role and role in roles:
            self.role_combo.setCurrentText(role)
        self.role_combo.blockSignals(False)
        self.role_combo.setVisible(bool(roles))
        if role_fixed:  # terminal slots are positions, not swappable roles
            self.role_combo.setEnabled(False)
            self.role_combo.setToolTip("Terminal slot (fixed)")
        self.role_combo.currentTextChanged.connect(
            lambda new_role: self.roleChangeRequested.emit(self._index, new_role)
        )
        layout.addWidget(self.role_combo)

        self.lock_button = QPushButton("Locked" if locked else "Lock")
        self.lock_button.setCheckable(True)
        self.lock_button.setChecked(locked)
        self.lock_button.setFixedWidth(64)
        self.lock_button.setToolTip("Pin this swatch across re-extractions")
        self._apply_lock_button_style(locked)
        self.lock_button.toggled.connect(self._on_lock_toggled)
        layout.addWidget(self.lock_button)

    def _apply_card_style(self, locked: bool) -> None:
        if locked:
            self.setStyleSheet(
                "QFrame#colorCard { background-color: #F4F8FF; border: 1.5px solid #2E6CDC; border-radius: 6px; }"
                "QFrame#colorCard:hover { border: 1.5px solid #2157BD; }"
            )
        else:
            self.setStyleSheet(
                "QFrame#colorCard { background-color: #FFFFFF; border: 1px solid #D5DAE2; border-radius: 6px; }"
                "QFrame#colorCard:hover { border: 1px solid #8A96A8; }"
            )

    def _apply_lock_button_style(self, locked: bool) -> None:
        if locked:
            self.lock_button.setStyleSheet(
                "QPushButton { background-color: #E3EDFF; color: #1E54BA; border: 1px solid #86ADEE; "
                "border-radius: 4px; padding: 3px 6px; font-size: 11px; font-weight: 600; }"
            )
        else:
            self.lock_button.setStyleSheet(
                "QPushButton { background-color: #FFFFFF; color: #4A5362; border: 1px solid #C6CDD8; "
                "border-radius: 4px; padding: 3px 6px; font-size: 11px; font-weight: 500; }"
            )

    def _on_lock_toggled(self, checked: bool) -> None:
        self.lock_button.setText("Locked" if checked else "Lock")
        self._apply_card_style(checked)
        self._apply_lock_button_style(checked)
        self.lockToggled.emit(self._index, checked)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            target = self.childAt(event.position().toPoint())
            if target is not None and (
                target is self.role_combo
                or self.role_combo.isAncestorOf(target)
                or target is self.lock_button
                or self.lock_button.isAncestorOf(target)
            ):
                super().mousePressEvent(event)
                return

            clipboard = QGuiApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(self._hex)
            self.clicked.emit(self._hex)
            event.accept()
            return
        super().mousePressEvent(event)


class ResultsPanelWidget(QWidget):
    """Scrollable swatch list, auto-role reset, and Copy / Export controls."""

    colorCopied = Signal(str)
    paletteCopied = Signal(str, object)
    paletteExported = Signal(str, object)
    lockToggled = Signal(int, bool)
    roleChangeRequested = Signal(int, str)
    autoRolesRequested = Signal()
    themeNameChanged = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._colors: list[RGB] = []
        self._roles: list[str] = []
        self._cards: list[ColorCardWidget] = []
        self._export_dir_provider: Callable[[], Path | None] = lambda: None
        self._export_path_override: Path | None = None
        self._copy_reset_timer = QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.timeout.connect(lambda: self.copy_button.setText("Copy"))
        self._export_reset_timer = QTimer(self)
        self._export_reset_timer.setSingleShot(True)
        self._export_reset_timer.timeout.connect(lambda: self.export_button.setText("Export"))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Editable theme name row
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        name_lbl = QLabel("Theme Name")
        self.theme_name_edit = QLineEdit()
        self.theme_name_edit.setPlaceholderText("Theme name...")
        self.theme_name_edit.textChanged.connect(self.themeNameChanged.emit)
        self.theme_name_edit.textChanged.connect(self._clear_export_path_override)
        name_row.addWidget(name_lbl)
        name_row.addWidget(self.theme_name_edit, stretch=1)
        layout.addLayout(name_row)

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

        # Bottom bar: Auto Roles (left) + Export format, Copy, Export (right)
        export_bar = QHBoxLayout()
        export_bar.setSpacing(6)

        self.auto_roles_button = QPushButton("Auto Roles")
        self.auto_roles_button.setEnabled(False)
        self.auto_roles_button.setToolTip("Restore automatic semantic role assignment")
        self.auto_roles_button.clicked.connect(self.autoRolesRequested.emit)
        export_bar.addWidget(self.auto_roles_button)

        export_bar.addStretch(1)

        self.export_combo = QComboBox()
        for fmt in ExportFormat:
            self.export_combo.addItem(fmt.value, fmt.value)
        self.export_combo.setEnabled(False)
        self.export_combo.currentIndexChanged.connect(self._clear_export_path_override)
        export_bar.addWidget(self.export_combo)

        self.copy_button = QPushButton("Copy")
        self.copy_button.setEnabled(False)
        self.copy_button.setToolTip("Copy formatted theme to clipboard")
        self.copy_button.clicked.connect(self.copy_to_clipboard)
        export_bar.addWidget(self.copy_button)

        self.export_button = QPushButton("Export")
        self.export_button.setEnabled(False)
        self.export_button.setToolTip("Save formatted theme to a file")
        self.export_button.clicked.connect(self.export_to_file_dialog)
        export_bar.addWidget(self.export_button)
        self.cli_button = QPushButton("CLI Command")
        self.cli_button.setEnabled(False)
        export_bar.addWidget(self.cli_button)
        # Not in the export bar: MainWindow places it beside Open Recipe…. It is created here so it
        # is enabled and disabled together with CLI Command (both describe the displayed export).
        self.save_recipe_button = QPushButton("Save Recipe…")
        self.save_recipe_button.setEnabled(False)
        self.save_recipe_button.setToolTip("Save the source, settings, and export path as a recipe file")

        layout.addLayout(export_bar)

    @property
    def cards(self) -> list[ColorCardWidget]:
        return list(self._cards)

    @property
    def current_colors(self) -> list[RGB]:
        return list(self._colors)

    @property
    def current_roles(self) -> list[str]:
        return list(self._roles)

    @property
    def theme_name(self) -> str:
        return self.theme_name_edit.text().strip()

    def set_theme_name(self, name: str) -> None:
        self.theme_name_edit.setText(name)

    def set_default_export_dir(self, directory: Path | None) -> None:
        """Use a fixed folder as the Export dialog's starting folder."""
        fixed = Path(directory) if directory is not None else None
        self._export_dir_provider = lambda: fixed

    def set_export_dir_provider(self, provider: Callable[[], Path | None]) -> None:
        """Compute the Export dialog's starting folder each time the dialog opens."""
        self._export_dir_provider = provider

    def set_export_path_override(self, path: Path | None) -> None:
        """Use `path` as the export path until the theme name or format changes."""
        self._export_path_override = Path(path) if path is not None else None

    def _clear_export_path_override(self, *_args: object) -> None:
        self._export_path_override = None

    def set_selected_format(self, fmt: ExportFormat) -> None:
        index = self.export_combo.findData(fmt.value)
        if index >= 0:
            self.export_combo.setCurrentIndex(index)

    def selected_format(self) -> ExportFormat:
        fmt = self.export_combo.currentData()
        if isinstance(fmt, ExportFormat):
            return fmt
        if isinstance(fmt, str):
            try:
                return ExportFormat(fmt)
            except ValueError:
                pass
        text = self.export_combo.currentText()
        try:
            return ExportFormat(text)
        except ValueError:
            return ExportFormat.JSON_RGB

    def set_palette(
        self,
        colors: Sequence[RGB],
        assignment: ThemeAssignment | None = None,
        locked_indices: set[int] | None = None,
        fixed_roles: Sequence[str] | None = None,
    ) -> None:
        """Show swatches. `fixed_roles` labels each swatch with a slot that cannot be reassigned."""
        self._clear_cards()
        self._colors = list(colors)

        if not self._colors:
            self._roles = []
            self._empty_label.show()
            self.auto_roles_button.setEnabled(False)
            self.export_combo.setEnabled(False)
            self.copy_button.setEnabled(False)
            self.export_button.setEnabled(False)
            self.cli_button.setEnabled(False)
            self.save_recipe_button.setEnabled(False)
            return

        self._empty_label.hide()
        if fixed_roles is not None:
            roles = list(fixed_roles)
        else:
            roles = list(assignment.role_by_index) if assignment is not None else []
        self._roles = list(roles)
        available_roles = (
            active_roles_for_count(len(self._colors))
            if fixed_roles is None and assignment is not None and MIN_COLORS <= len(self._colors) <= MAX_COLORS
            else ()
        )
        locked_set = locked_indices or set()

        insert_pos = max(0, self._list_layout.count() - 1)
        for idx, rgb in enumerate(self._colors):
            role = roles[idx] if idx < len(roles) else ""
            card = ColorCardWidget(
                index=idx,
                rgb=rgb,
                role=role,
                available_roles=available_roles,
                locked=(idx in locked_set),
                role_fixed=fixed_roles is not None,
            )
            card.clicked.connect(self.colorCopied.emit)
            card.lockToggled.connect(self.lockToggled.emit)
            card.roleChangeRequested.connect(self.roleChangeRequested.emit)
            self._list_layout.insertWidget(insert_pos + idx, card)
            self._cards.append(card)

        self.auto_roles_button.setEnabled(fixed_roles is None)
        self.export_combo.setEnabled(True)
        self.copy_button.setEnabled(True)
        self.export_button.setEnabled(True)
        self.cli_button.setEnabled(True)
        self.save_recipe_button.setEnabled(True)

    def clear(self) -> None:
        self.set_palette([], None, None)
        self._export_path_override = None

    def _clear_cards(self) -> None:
        for card in self._cards:
            self._list_layout.removeWidget(card)
            card.hide()
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()

    def format_current_palette(self) -> tuple[str, ExportFormat]:
        fmt = self.selected_format()
        if not self._colors:
            return "", fmt
        roles = self._roles if len(self._roles) == len(self._colors) else None
        text = export_palette(
            self._colors,
            fmt,
            roles=roles,
            theme_name=self.theme_name or None,
        )
        return text, fmt

    def copy_to_clipboard(self) -> str:
        text, fmt = self.format_current_palette()
        if not text:
            return ""
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
        self.copy_button.setText("Copied!")
        self._copy_reset_timer.start(1400)
        self.paletteCopied.emit(text, fmt)
        return text

    def default_export_path(self) -> str:
        if self._export_path_override is not None:
            return str(self._export_path_override)
        filename = default_export_filename(self.theme_name, self.selected_format())
        export_dir = self._export_dir_provider()
        if export_dir is not None and export_dir.is_dir():
            return str(export_dir / filename)
        # Explicit folder so the native save panel doesn't reuse the Open dialog's folder.
        return str(Path.home() / filename)

    def export_to_file(self, path: str | Path) -> Path:
        text, fmt = self.format_current_palette()
        resolved = Path(path)
        resolved.write_text(text + "\n", encoding="utf-8")
        self.export_button.setText("Saved!")
        self._export_reset_timer.start(1400)
        self.paletteExported.emit(str(resolved), fmt)
        return resolved

    def export_to_file_dialog(self) -> Path | None:
        if not self._colors:
            return None
        fmt = self.selected_format()
        selected_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Theme",
            self.default_export_path(),
            export_file_filter(fmt),
        )
        if not selected_path:
            return None
        try:
            return self.export_to_file(selected_path)
        except OSError as exc:
            QMessageBox.warning(self, "Export Failed", f"Could not save {selected_path}:\n{exc}")
            return None
