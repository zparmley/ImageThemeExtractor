"""Interactive ternary triangle picker for Dominant / Gradient / Disparate weights."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from imagethemeextractor.core.models import DistributionWeights

Point2D = tuple[float, float]


def barycentric_to_xy(
    w_dom: float,
    w_disp: float,
    w_grad: float,
    v_top: Point2D,
    v_left: Point2D,
    v_right: Point2D,
) -> Point2D:
    """Convert (dominant, disparate, gradient) weights to 2D canvas coordinates.

    v_top corresponds to Dominant, v_left to Gradient, and v_right to Disparate.
    """
    weights = DistributionWeights(w_dom, w_disp, w_grad).normalized()
    x = weights.dominant * v_top[0] + weights.gradient * v_left[0] + weights.disparate * v_right[0]
    y = weights.dominant * v_top[1] + weights.gradient * v_left[1] + weights.disparate * v_right[1]
    return (x, y)


def _project_point_to_segment(px: float, py: float, a: Point2D, b: Point2D) -> Point2D:
    ax, ay = a
    bx, by = b
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq <= 1e-12:
        return a
    t = ((px - ax) * abx + (py - ay) * aby) / ab_len_sq
    t = max(0.0, min(1.0, t))
    return (ax + t * abx, ay + t * aby)


def _raw_barycentric(px: float, py: float, v_top: Point2D, v_left: Point2D, v_right: Point2D) -> tuple[float, float, float]:
    x1, y1 = v_top
    x2, y2 = v_left
    x3, y3 = v_right
    denom = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    if abs(denom) <= 1e-12:
        return (1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0)
    w_top = ((y2 - y3) * (px - x3) + (x3 - x2) * (py - y3)) / denom
    w_left = ((y3 - y1) * (px - x3) + (x1 - x3) * (py - y3)) / denom
    w_right = 1.0 - w_top - w_left
    return (w_top, w_left, w_right)


def xy_to_barycentric_clamped(
    x: float,
    y: float,
    v_top: Point2D,
    v_left: Point2D,
    v_right: Point2D,
) -> DistributionWeights:
    """Convert 2D canvas coordinates to normalized DistributionWeights clamped inside the triangle."""
    w_top, w_left, w_right = _raw_barycentric(x, y, v_top, v_left, v_right)
    if w_top >= 0.0 and w_left >= 0.0 and w_right >= 0.0:
        return DistributionWeights(dominant=w_top, disparate=w_right, gradient=w_left).normalized()

    # Clamp to nearest point on the triangle boundary
    candidates = [
        _project_point_to_segment(x, y, v_top, v_left),
        _project_point_to_segment(x, y, v_left, v_right),
        _project_point_to_segment(x, y, v_right, v_top),
    ]
    best_pt = min(candidates, key=lambda pt: (pt[0] - x) ** 2 + (pt[1] - y) ** 2)
    cw_top, cw_left, cw_right = _raw_barycentric(best_pt[0], best_pt[1], v_top, v_left, v_right)
    return DistributionWeights(
        dominant=max(0.0, cw_top),
        disparate=max(0.0, cw_right),
        gradient=max(0.0, cw_left),
    ).normalized()


class TernaryPickerWidget(QWidget):
    """Equilateral triangle picker balancing Dominant, Gradient, and Disparate axes."""

    weightsChanged = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._weights = DistributionWeights.BALANCED
        self._dragging = False
        self.setMinimumSize(180, 170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setToolTip(
            "Drag inside the triangle to blend Dominant, Gradient, and Disparate color selection.\n"
            "Click a corner label to snap directly to that axis."
        )

    @property
    def weights(self) -> DistributionWeights:
        return self._weights

    def set_weights(self, weights: DistributionWeights, emit_signal: bool = False) -> None:
        normalized = weights.normalized()
        self._weights = normalized
        self.update()
        if emit_signal:
            self.weightsChanged.emit(self._weights)

    def reset(self) -> None:
        self.set_weights(DistributionWeights.BALANCED, emit_signal=True)

    def _triangle_vertices(self) -> tuple[Point2D, Point2D, Point2D]:
        w = float(self.width())
        h = float(self.height())
        top_pad = 24.0
        bottom_pad = 38.0
        side_pad = 28.0

        avail_w = max(40.0, w - 2.0 * side_pad)
        avail_h = max(40.0, h - top_pad - bottom_pad)

        # Fit an equilateral triangle cleanly within available area
        side = min(avail_w, avail_h * 2.0 / math.sqrt(3.0))
        tri_h = side * math.sqrt(3.0) / 2.0

        cx = w / 2.0
        top_y = top_pad + (avail_h - tri_h) / 2.0
        bot_y = top_y + tri_h

        v_top = (cx, top_y)
        v_left = (cx - side / 2.0, bot_y)
        v_right = (cx + side / 2.0, bot_y)
        return v_top, v_left, v_right

    def _vertex_label_rects(self, v_top: Point2D, v_left: Point2D, v_right: Point2D) -> dict[str, QRectF]:
        return {
            "dominant": QRectF(v_top[0] - 48, v_top[1] - 22, 96, 20),
            "gradient": QRectF(v_left[0] - 26, v_left[1] + 4, 82, 18),
            "disparate": QRectF(v_right[0] - 56, v_right[1] + 4, 82, 18),
        }

    def _update_from_pos(self, pos: QPointF) -> None:
        v_top, v_left, v_right = self._triangle_vertices()
        new_weights = xy_to_barycentric_clamped(pos.x(), pos.y(), v_top, v_left, v_right)
        self._weights = new_weights
        self.update()
        self.weightsChanged.emit(self._weights)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            v_top, v_left, v_right = self._triangle_vertices()
            rects = self._vertex_label_rects(v_top, v_left, v_right)
            if rects["dominant"].contains(pos):
                self.set_weights(DistributionWeights(1.0, 0.0, 0.0), emit_signal=True)
                return
            if rects["gradient"].contains(pos):
                self.set_weights(DistributionWeights(0.0, 0.0, 1.0), emit_signal=True)
                return
            if rects["disparate"].contains(pos):
                self.set_weights(DistributionWeights(0.0, 1.0, 0.0), emit_signal=True)
                return

            self._dragging = True
            self._update_from_pos(pos)
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._update_from_pos(event.position())
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        v_top, v_left, v_right = self._triangle_vertices()
        poly = QPolygonF([QPointF(*v_top), QPointF(*v_left), QPointF(*v_right)])

        # Triangle fill
        path = QPainterPath()
        path.addPolygon(poly)
        painter.fillPath(path, QColor(246, 247, 249))

        # Interior guide lines from centroid to vertices + midlines
        centroid = barycentric_to_xy(1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0, v_top, v_left, v_right)
        guide_pen = QPen(QColor(210, 214, 222), 1.0, Qt.PenStyle.DashLine)
        painter.setPen(guide_pen)
        for vx, vy in (v_top, v_left, v_right):
            painter.drawLine(QPointF(*centroid), QPointF(vx, vy))

        # Outer triangle border
        painter.setPen(QPen(QColor(135, 142, 155), 1.6))
        painter.drawPolygon(poly)

        # Centroid dot
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(170, 177, 190))
        painter.drawEllipse(QPointF(*centroid), 2.5, 2.5)

        # Vertex labels
        font = QFont(self.font())
        font.setPointSize(max(9, font.pointSize() - 1))
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(55, 62, 74))

        rects = self._vertex_label_rects(v_top, v_left, v_right)
        painter.drawText(rects["dominant"], Qt.AlignmentFlag.AlignCenter, "Dominant")
        painter.drawText(rects["gradient"], Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Gradient")
        painter.drawText(rects["disparate"], Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "Disparate")

        # Current puck position
        px, py = barycentric_to_xy(
            self._weights.dominant,
            self._weights.disparate,
            self._weights.gradient,
            v_top,
            v_left,
            v_right,
        )
        painter.setPen(QPen(QColor(255, 255, 255), 2.0))
        painter.setBrush(QColor(46, 108, 220))
        painter.drawEllipse(QPointF(px, py), 6.5, 6.5)

        # Compact percentage readout along the bottom
        readout_font = QFont(self.font())
        readout_font.setPointSize(max(8, readout_font.pointSize() - 2))
        painter.setFont(readout_font)
        painter.setPen(QColor(100, 108, 122))
        dom_pct = round(self._weights.dominant * 100)
        grad_pct = round(self._weights.gradient * 100)
        disp_pct = max(0, 100 - dom_pct - grad_pct)
        readout = f"Dom {dom_pct}%  ·  Grad {grad_pct}%  ·  Disp {disp_pct}%"
        readout_rect = QRectF(4, self.height() - 18, self.width() - 8, 16)
        painter.drawText(readout_rect, Qt.AlignmentFlag.AlignCenter, readout)
