"""Progressive miniature themed UI scene demonstrating 2..8 extracted colors."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)

from imagethemeextractor.core.color_space import contrasting_bw, rgb_to_hex
from imagethemeextractor.core.models import RGB, ThemeAssignment


def _css_rgb(rgb: RGB) -> str:
    return f"rgb({rgb[0]}, {rgb[1]}, {rgb[2]})"


class ExampleSceneWidget(QWidget):
    """Live themed preview card adapting its visual hierarchy to 2..8 colors."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._colors: list[RGB] = []
        self._assignment: ThemeAssignment | None = None
        self.setMinimumSize(280, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._canvas = QFrame()
        self._canvas.setObjectName("sceneCanvas")
        canvas_layout = QVBoxLayout(self._canvas)
        canvas_layout.setContentsMargins(16, 14, 16, 14)
        canvas_layout.setSpacing(10)

        self._empty_label = QLabel("Extract a palette to preview your colors in a miniature UI scene.")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setWordWrap(True)
        canvas_layout.addWidget(self._empty_label)

        # Elevated card surface (used directly from 2..8; styled as surface when >= 4)
        self._card = QFrame()
        self._card.setObjectName("sceneCard")
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(14, 12, 14, 12)
        card_layout.setSpacing(8)

        # Top row: Secondary pill badge (5+) & Highlight accent strip (8)
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self._badge = QLabel("FEATURED THEME")
        self._badge.setObjectName("sceneBadge")
        top_row.addWidget(self._badge)

        self._highlight_chip = QLabel("HIGHLIGHT")
        self._highlight_chip.setObjectName("sceneHighlightChip")
        top_row.addWidget(self._highlight_chip)
        top_row.addStretch(1)
        card_layout.addLayout(top_row)

        # Headline & muted metadata
        self._headline = QLabel("Mountain Lake Expedition")
        self._headline.setObjectName("sceneHeadline")
        card_layout.addWidget(self._headline)

        self._muted_meta = QLabel("Curated palette preview · Updated live")
        self._muted_meta.setObjectName("sceneMutedMeta")
        card_layout.addWidget(self._muted_meta)

        # Divider line (7+)
        self._divider = QFrame()
        self._divider.setFixedHeight(2)
        self._divider.setObjectName("sceneDivider")
        card_layout.addWidget(self._divider)

        # Body paragraph (2+)
        self._body = QLabel(
            "Extracted colors balance legibility and personality across canvas, typography, and interactive accents."
        )
        self._body.setWordWrap(True)
        self._body.setObjectName("sceneBody")
        card_layout.addWidget(self._body)

        # Action row: Primary CTA button (3+) + mini highlight bars (8)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self._cta_btn = QPushButton("Explore Theme")
        self._cta_btn.setObjectName("sceneCta")
        self._cta_btn.setEnabled(False)
        action_row.addWidget(self._cta_btn)

        action_row.addItem(QSpacerItem(10, 10, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum))

        self._mini_bars: list[QFrame] = []
        bars_layout = QHBoxLayout()
        bars_layout.setSpacing(4)
        for _ in range(4):
            bar = QFrame()
            bar.setFixedSize(10, 18)
            bars_layout.addWidget(bar)
            self._mini_bars.append(bar)
        action_row.addLayout(bars_layout)
        card_layout.addLayout(action_row)

        canvas_layout.addWidget(self._card)
        canvas_layout.addStretch(1)
        outer.addWidget(self._canvas)

        self.clear()

    @property
    def active_color_count(self) -> int:
        return len(self._colors)

    def set_title(self, title: str) -> None:
        self._headline.setText(title.strip() or "Mountain Lake Expedition")

    def clear(self) -> None:
        self._colors = []
        self._assignment = None
        self._empty_label.show()
        self._card.hide()
        self._canvas.setStyleSheet(
            "QFrame#sceneCanvas { background-color: rgb(242, 244, 247); border: 1px solid rgb(210, 214, 222); border-radius: 6px; }"
        )
        self._empty_label.setStyleSheet("color: rgb(115, 122, 134); border: none; background: transparent;")

    def set_palette(self, colors: Sequence[RGB], assignment: ThemeAssignment | None) -> None:
        if not colors or assignment is None:
            self.clear()
            return

        self._colors = list(colors)
        self._assignment = assignment
        n = len(colors)

        self._empty_label.hide()
        self._card.show()

        bg = assignment.background
        text = assignment.text
        surface = assignment.surface if n >= 4 and assignment.surface is not None else bg
        border_col = assignment.border if n >= 7 and assignment.border is not None else None

        self._canvas.setStyleSheet(
            f"QFrame#sceneCanvas {{ background-color: {_css_rgb(bg)}; border: 1px solid rgba(128,128,128,0.25); border-radius: 6px; }}"
        )

        if border_col is not None:
            card_border = f"2px solid {_css_rgb(border_col)}"
        elif n >= 4:
            card_border = "1px solid rgba(128, 128, 128, 0.22)"
        else:
            card_border = "none"

        self._card.setStyleSheet(
            f"QFrame#sceneCard {{ background-color: {_css_rgb(surface)}; border: {card_border}; border-radius: 8px; }}"
        )

        # Headline + Body (2+)
        self._headline.setStyleSheet(
            f"color: {_css_rgb(text)}; font-size: 15px; font-weight: 700; background: transparent; border: none;"
        )
        self._body.setStyleSheet(
            f"color: {_css_rgb(text)}; font-size: 11.5px; background: transparent; border: none;"
        )

        # Primary Accent Button (3+)
        if n >= 3 and assignment.accent is not None:
            acc = assignment.accent
            acc_fg = contrasting_bw(acc)
            self._cta_btn.show()
            self._cta_btn.setStyleSheet(
                f"QPushButton#sceneCta {{ background-color: {_css_rgb(acc)}; color: {_css_rgb(acc_fg)}; "
                f"border: none; border-radius: 5px; padding: 6px 12px; font-weight: 600; font-size: 11.5px; }}"
            )
        else:
            self._cta_btn.hide()

        # Secondary Accent Pill Badge (5+)
        if n >= 5 and assignment.accent_secondary is not None:
            acc2 = assignment.accent_secondary
            acc2_fg = contrasting_bw(acc2)
            self._badge.show()
            self._badge.setStyleSheet(
                f"background-color: {_css_rgb(acc2)}; color: {_css_rgb(acc2_fg)}; "
                f"border-radius: 9px; padding: 2px 8px; font-size: 9.5px; font-weight: 700; border: none;"
            )
        else:
            self._badge.hide()

        # Muted metadata text (6+)
        if n >= 6 and assignment.muted_text is not None:
            self._muted_meta.show()
            self._muted_meta.setStyleSheet(
                f"color: {_css_rgb(assignment.muted_text)}; font-size: 10.5px; background: transparent; border: none;"
            )
        else:
            self._muted_meta.hide()

        # Divider (7+)
        if n >= 7 and border_col is not None:
            self._divider.show()
            self._divider.setStyleSheet(f"background-color: {_css_rgb(border_col)}; border: none;")
        else:
            self._divider.hide()

        # Highlight chip + mini palette bar strip (8)
        if n >= 8 and assignment.highlight is not None:
            hl = assignment.highlight
            hl_fg = contrasting_bw(hl)
            self._highlight_chip.show()
            self._highlight_chip.setText(rgb_to_hex(hl))
            self._highlight_chip.setStyleSheet(
                f"background-color: {_css_rgb(hl)}; color: {_css_rgb(hl_fg)}; "
                f"border-radius: 9px; padding: 2px 8px; font-size: 9.5px; font-weight: 700; border: none;"
            )
            bar_colors = [
                assignment.accent or text,
                assignment.accent_secondary or text,
                hl,
                border_col or text,
            ]
            for bar, col in zip(self._mini_bars, bar_colors):
                bar.show()
                bar.setStyleSheet(f"background-color: {_css_rgb(col)}; border-radius: 3px; border: none;")
        else:
            self._highlight_chip.hide()
            for bar in self._mini_bars:
                bar.hide()
