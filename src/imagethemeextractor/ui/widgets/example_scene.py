"""Progressive miniature themed UI scene demonstrating 2..16 extracted colors."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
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


def _apply_pill_style(label: QLabel, bg: RGB) -> None:
    fg = contrasting_bw(bg)
    label.setStyleSheet(
        f"background-color: {_css_rgb(bg)}; color: {_css_rgb(fg)}; "
        f"border-radius: 9px; padding: 2px 8px; font-size: 9.5px; font-weight: 700; border: none;"
    )


class ExampleSceneWidget(QWidget):
    """Live themed preview card adapting its visual hierarchy to 2..16 colors."""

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

        self._empty_label = QLabel(self.EMPTY_MESSAGE)
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setWordWrap(True)
        canvas_layout.addWidget(self._empty_label)

        # Elevated card surface (used directly from 2..16; styled as surface when >= 4)
        self._card = QFrame()
        self._card.setObjectName("sceneCard")
        self._card_shadow = QGraphicsDropShadowEffect(self._card)
        self._card_shadow.setBlurRadius(16)
        self._card_shadow.setOffset(0, 4)
        self._card_shadow.setEnabled(False)
        self._card.setGraphicsEffect(self._card_shadow)

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(14, 12, 14, 12)
        card_layout.setSpacing(7)

        # Top row: Accent 2 (5+), Highlight (8+), Accent 3 (9+), Accent 4 (13+)
        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        self._badge = QLabel("FEATURED THEME")
        self._badge.setObjectName("sceneBadge")
        top_row.addWidget(self._badge)

        self._highlight_chip = QLabel("HIGHLIGHT")
        self._highlight_chip.setObjectName("sceneHighlightChip")
        top_row.addWidget(self._highlight_chip)

        self._accent3_chip = QLabel("ACCENT 3")
        self._accent3_chip.setObjectName("sceneAccent3Chip")
        top_row.addWidget(self._accent3_chip)

        self._accent4_chip = QLabel("ACCENT 4")
        self._accent4_chip.setObjectName("sceneAccent4Chip")
        top_row.addWidget(self._accent4_chip)

        top_row.addStretch(1)
        card_layout.addLayout(top_row)

        # Headline & muted metadata
        self._headline = QLabel("Mountain Lake Expedition")
        self._headline.setObjectName("sceneHeadline")
        card_layout.addWidget(self._headline)

        self._muted_meta = QLabel("Curated palette preview · Updated live")
        self._muted_meta.setObjectName("sceneMutedMeta")
        card_layout.addWidget(self._muted_meta)

        # Divider line (7+, styled with Divider role at 11+)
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

        # Nested inner panel (10+ Surface 2, 14+ Surface 3 tile, 15+ Muted 2, 16+ Border 2)
        self._inner_panel = QFrame()
        self._inner_panel.setObjectName("sceneInnerPanel")
        inner_layout = QHBoxLayout(self._inner_panel)
        inner_layout.setContentsMargins(8, 6, 8, 6)
        inner_layout.setSpacing(8)

        inner_text_col = QVBoxLayout()
        inner_text_col.setSpacing(1)
        self._inner_title = QLabel("Elevated Panel")
        self._inner_title.setObjectName("sceneInnerTitle")
        inner_text_col.addWidget(self._inner_title)

        self._inner_caption = QLabel("Subtle caption · Secondary muted")
        self._inner_caption.setObjectName("sceneInnerCaption")
        inner_text_col.addWidget(self._inner_caption)
        inner_layout.addLayout(inner_text_col, stretch=1)

        self._surface3_tile = QLabel("SURFACE 3")
        self._surface3_tile.setObjectName("sceneSurface3Tile")
        self._surface3_tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inner_layout.addWidget(self._surface3_tile)
        card_layout.addWidget(self._inner_panel)

        # Secondary divider between inner panel and action row (11+)
        self._action_divider = QFrame()
        self._action_divider.setFixedHeight(1)
        self._action_divider.setObjectName("sceneActionDivider")
        card_layout.addWidget(self._action_divider)

        # Action row: Primary CTA button (3+) + mini palette bars (8+: 4 bars, 9+: 5, 13+: 6)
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
        for _ in range(6):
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

    EMPTY_MESSAGE = "Extract a palette to preview your colors in a miniature UI scene."

    def clear(self, message: str | None = None) -> None:
        self._colors = []
        self._assignment = None
        self._empty_label.setText(message or self.EMPTY_MESSAGE)
        self._empty_label.show()
        self._card.hide()
        self._accent3_chip.hide()
        self._accent4_chip.hide()
        self._inner_panel.hide()
        self._inner_caption.hide()
        self._surface3_tile.hide()
        self._action_divider.hide()
        self._card_shadow.setEnabled(False)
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

        # Card drop shadow (12+ Shadow)
        if n >= 12 and assignment.shadow is not None:
            self._card_shadow.setColor(QColor(*assignment.shadow))
            self._card_shadow.setEnabled(True)
        else:
            self._card_shadow.setEnabled(False)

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
            self._badge.show()
            _apply_pill_style(self._badge, assignment.accent_secondary)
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

        # Divider (7..10 uses Border; 11+ uses dedicated Divider role on both 1px rules)
        if n >= 11 and assignment.divider is not None:
            div_css = f"background-color: {_css_rgb(assignment.divider)}; border: none;"
            self._divider.setFixedHeight(1)
            self._divider.show()
            self._divider.setStyleSheet(div_css)
            self._action_divider.show()
            self._action_divider.setStyleSheet(div_css)
        elif n >= 7 and border_col is not None:
            self._divider.setFixedHeight(2)
            self._divider.show()
            self._divider.setStyleSheet(f"background-color: {_css_rgb(border_col)}; border: none;")
            self._action_divider.hide()
        else:
            self._divider.hide()
            self._action_divider.hide()

        # Highlight chip (8+)
        if n >= 8 and assignment.highlight is not None:
            hl = assignment.highlight
            self._highlight_chip.show()
            self._highlight_chip.setText(rgb_to_hex(hl))
            _apply_pill_style(self._highlight_chip, hl)
        else:
            self._highlight_chip.hide()

        # Accent 3 chip (9+)
        if n >= 9 and assignment.accent_tertiary is not None:
            self._accent3_chip.show()
            _apply_pill_style(self._accent3_chip, assignment.accent_tertiary)
        else:
            self._accent3_chip.hide()

        # Accent 4 chip (13+)
        if n >= 13 and assignment.accent_quaternary is not None:
            self._accent4_chip.show()
            _apply_pill_style(self._accent4_chip, assignment.accent_quaternary)
        else:
            self._accent4_chip.hide()

        # Inner nested panel (10+ Surface 2, 14+ Surface 3, 15+ Muted 2, 16+ Border 2)
        if n >= 10 and assignment.surface_secondary is not None:
            if n >= 16 and assignment.border_secondary is not None:
                inner_border = f"1.5px solid {_css_rgb(assignment.border_secondary)}"
            else:
                inner_border = "1px solid rgba(128, 128, 128, 0.22)"
            self._inner_panel.show()
            self._inner_panel.setStyleSheet(
                f"QFrame#sceneInnerPanel {{ background-color: {_css_rgb(assignment.surface_secondary)}; "
                f"border: {inner_border}; border-radius: 6px; }}"
            )
            self._inner_title.setStyleSheet(
                f"color: {_css_rgb(text)}; font-size: 11px; font-weight: 600; background: transparent; border: none;"
            )
            if n >= 15 and assignment.muted_secondary is not None:
                self._inner_caption.show()
                self._inner_caption.setStyleSheet(
                    f"color: {_css_rgb(assignment.muted_secondary)}; font-size: 9.5px; background: transparent; border: none;"
                )
            else:
                self._inner_caption.hide()

            if n >= 14 and assignment.surface_tertiary is not None:
                s3 = assignment.surface_tertiary
                s3_fg = contrasting_bw(s3)
                s3_border = (
                    f"1px solid {_css_rgb(assignment.border_secondary)}"
                    if n >= 16 and assignment.border_secondary is not None
                    else "1px solid rgba(128, 128, 128, 0.22)"
                )
                self._surface3_tile.show()
                self._surface3_tile.setStyleSheet(
                    f"background-color: {_css_rgb(s3)}; color: {_css_rgb(s3_fg)}; "
                    f"border: {s3_border}; border-radius: 4px; padding: 3px 7px; font-size: 9px; font-weight: 700;"
                )
            else:
                self._surface3_tile.hide()
        else:
            self._inner_panel.hide()
            self._inner_caption.hide()
            self._surface3_tile.hide()

        # Mini palette bars (8+: 4 bars, 9+: 5th bar Accent 3, 13+: 6th bar Accent 4)
        if n >= 8 and assignment.highlight is not None:
            bar_specs: list[RGB | None] = [
                assignment.accent or text,
                assignment.accent_secondary or text,
                assignment.highlight,
                border_col or text,
                assignment.accent_tertiary if n >= 9 else None,
                assignment.accent_quaternary if n >= 13 else None,
            ]
            for bar, col in zip(self._mini_bars, bar_specs):
                if col is not None:
                    bar.show()
                    bar.setStyleSheet(f"background-color: {_css_rgb(col)}; border-radius: 3px; border: none;")
                else:
                    bar.hide()
        else:
            for bar in self._mini_bars:
                bar.hide()
