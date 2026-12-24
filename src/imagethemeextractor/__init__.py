"""Application entry point for ImageThemeExtractor."""

from __future__ import annotations

import sys
from pathlib import Path

from imagethemeextractor.core.app_paths import migrate_legacy_data

APP_ICON_PATH = Path(__file__).parent / "assets" / "app_icon.png"

_APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #F4F5F7;
    color: #1F242D;
    font-size: 12px;
}
QLabel {
    background-color: transparent;
}
QGroupBox {
    font-weight: 600;
    color: #363E4B;
    border: 1px solid #D5DAE2;
    border-radius: 7px;
    margin-top: 10px;
    padding-top: 8px;
    background-color: #FAFBFD;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 5px;
    background-color: #F4F5F7;
}
QPushButton {
    background-color: #FFFFFF;
    border: 1px solid #C6CDD8;
    border-radius: 5px;
    padding: 5px 14px;
    font-weight: 500;
}
QPushButton:hover:enabled {
    background-color: #EFF2F6;
    border-color: #9FA9B8;
}
QPushButton:disabled {
    color: #9BA3B0;
    background-color: #ECEFF3;
}
QPushButton#primaryButton {
    background-color: #2E6CDC;
    color: #FFFFFF;
    border-color: #275EC2;
    font-weight: 600;
}
QPushButton#primaryButton:hover:enabled {
    background-color: #255BC0;
}
QPushButton#primaryButton:disabled {
    background-color: #AFC6F0;
    border-color: #A5BCE8;
    color: #F4F7FC;
}
QComboBox, QSpinBox, QLineEdit {
    background-color: #FFFFFF;
    border: 1px solid #C6CDD8;
    border-radius: 4px;
    padding: 3px 6px;
}
"""


def main() -> None:
    """Launch the ImageThemeExtractor PySide6 desktop GUI."""
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from imagethemeextractor.ui.main_window import MainWindow

    app = QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(APP_ICON_PATH)))  # also the macOS Dock / Cmd-Tab icon
    app.setStyle("Fusion")
    app.setStyleSheet(_APP_STYLESHEET)

    migrate_legacy_data()
    window = MainWindow()
    window.show()

    if owns_app:
        sys.exit(app.exec())
