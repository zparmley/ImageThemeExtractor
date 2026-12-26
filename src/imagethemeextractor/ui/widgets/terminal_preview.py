"""Miniature terminal window previewing a terminal palette (Terminal driver)."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from imagethemeextractor.core.ghostty import terminal_mapping_from_slots
from imagethemeextractor.core.kitty import kitty_colors_from_terminal
from imagethemeextractor.core.models import RGB

# Each preview line is a list of (text, color key) runs. Keys are Kitty settings or "colorN".
_LINES: tuple[tuple[tuple[str, str], ...], ...] = (
    (("~/photos", "color4"), (" on ", "foreground"), ("main", "color5"), (" $ ", "foreground"), ("ls -la", "foreground")),
    (("drwxr-xr-x  ", "color8"), ("albums/", "color4")),
    (("-rwxr-xr-x  ", "color8"), ("sync.sh", "color2")),
    (("lrwxr-xr-x  ", "color8"), ("latest", "color6"), (" -> 2026", "foreground")),
    (("-rw-r--r--  ", "color8"), ("notes.md", "foreground")),
    (("~/photos", "color4"), (" $ ", "foreground"), ("make", "foreground")),
    (("error:", "color1"), (" build failed in ", "foreground"), ("theme.py:42", "color3")),
    (("warning:", "color3"), (" unused import ", "foreground"), ("# noqa", "color8")),
    (("+ added line", "color2"), ("   ", "foreground"), ("- removed line", "color1")),
    (("docs: ", "foreground"), ("https://example.com/themes", "url_color")),
)
_SELECTED_LINE = 4  # drawn with the selection colors
_BRIGHT_LINE = ((" bold ", "color9"), ("bright ", "color10"), ("colors ", "color11"), ("look ", "color12"), ("like ", "color13"), ("this", "color14"))


def _qc(rgb: RGB) -> QColor:
    return QColor(int(rgb[0]), int(rgb[1]), int(rgb[2]))


class TerminalPreviewWidget(QWidget):
    """Paints a tab bar, shell output, a selection, the cursor and the 16 ANSI swatches."""

    EMPTY_MESSAGE = "Extract with the Terminal driver to preview a terminal theme."

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._colors: dict[str, object] | None = None
        self._title = ""
        self._message = self.EMPTY_MESSAGE
        self.setMinimumSize(280, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_palette(self, colors: Sequence[RGB], roles: Sequence[str]) -> None:
        self._colors = kitty_colors_from_terminal(terminal_mapping_from_slots(colors, roles))
        self.update()

    def set_title(self, title: str) -> None:
        self._title = title
        self.update()

    def clear(self, message: str | None = None) -> None:
        self._colors = None
        self._message = message or self.EMPTY_MESSAGE
        self.update()

    def colors(self) -> dict[str, object] | None:
        return self._colors

    def _c(self, key: str) -> QColor:
        assert self._colors is not None
        if key.startswith("color"):
            return _qc(self._colors["palette"][int(key[5:])])  # type: ignore[index]
        return _qc(self._colors[key])  # type: ignore[arg-type]

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(frame, 6, 6)

        if self._colors is None:
            p.fillPath(clip, QColor(242, 244, 247))
            p.setPen(QColor(115, 122, 134))
            p.drawText(frame.adjusted(16, 0, -16, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       self._message)
            p.end()
            return

        p.setClipPath(clip)
        p.fillRect(frame, self._c("background"))

        size = max(9.0, min(13.0, self.height() / 22.0))
        font = QFont("Menlo")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSizeF(size)
        p.setFont(font)
        fm = QFontMetricsF(font)
        line_h = fm.height() + 2
        char_w = fm.horizontalAdvance("M")

        # Tab bar: active tab in the accent, two inactive tabs.
        bar_h = line_h + 8
        p.fillRect(QRectF(frame.left(), frame.top(), frame.width(), bar_h), self._c("tab_bar_background"))
        tab_w = min(150.0, (frame.width() - 16) / 3)
        titles = [("1 nvim", False), (f"2 {self._title or 'zsh'}", True), ("3 logs", False)]
        for i, (title, active) in enumerate(titles):
            rect = QRectF(frame.left() + 6 + i * (tab_w + 4), frame.top() + 4, tab_w, bar_h - 8)
            p.fillRect(rect, self._c("active_tab_background" if active else "inactive_tab_background"))
            p.setPen(self._c("active_tab_foreground" if active else "inactive_tab_foreground"))
            text = fm.elidedText(title, Qt.TextElideMode.ElideRight, rect.width() - 12)
            p.drawText(rect.adjusted(6, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

        # Split: shell on the left, ANSI swatches on the right behind the active border.
        swatch = max(14.0, min(34.0, (frame.height() - bar_h - 24) / 4 - 6))
        grid_w = 4 * swatch + 3 * 6
        split_x = frame.right() - grid_w - 22
        p.fillRect(QRectF(split_x, frame.top() + bar_h, 2, frame.height() - bar_h), self._c("active_border_color"))
        for i in range(16):
            x = split_x + 12 + (i % 4) * (swatch + 6)
            y = frame.top() + bar_h + 12 + (i // 4) * (swatch + 6)
            p.fillRect(QRectF(x, y, swatch, swatch), self._c(f"color{i}"))

        x0 = frame.left() + 10
        y = frame.top() + bar_h + 6
        lines = list(_LINES) + [_BRIGHT_LINE]
        for n, runs in enumerate(lines):
            if y + line_h > frame.bottom() - line_h:
                break
            selected = n == _SELECTED_LINE
            x = x0
            if selected:
                width = sum(len(t) for t, _ in runs) * char_w
                p.fillRect(QRectF(x0 - 2, y, width + 4, line_h), self._c("selection_background"))
            for text, key in runs:
                p.setPen(self._c("selection_foreground" if selected else key))
                p.drawText(QRectF(x, y, split_x - x, line_h), Qt.AlignmentFlag.AlignVCenter, text)
                x += len(text) * char_w
            y += line_h

        # Prompt with a block cursor.
        p.setPen(self._c("color4"))
        p.drawText(QRectF(x0, y, split_x - x0, line_h), Qt.AlignmentFlag.AlignVCenter, "~/photos")
        x = x0 + 8 * char_w
        p.setPen(self._c("foreground"))
        p.drawText(QRectF(x, y, split_x - x, line_h), Qt.AlignmentFlag.AlignVCenter, " $ ")
        x += 3 * char_w
        p.fillRect(QRectF(x, y + 1, char_w, line_h - 2), self._c("cursor"))
        p.setPen(self._c("cursor_text_color"))
        p.drawText(QRectF(x, y, char_w, line_h), Qt.AlignmentFlag.AlignCenter, "g")
        p.end()
