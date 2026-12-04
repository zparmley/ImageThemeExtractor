"""Aspect-preserving image preview widget with drag-and-drop and eyedropper picking."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps
from PySide6.QtCore import QPoint, QPointF, QRect, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from imagethemeextractor.core.color_space import rgb_to_hex
from imagethemeextractor.core.models import RGB

_SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif", ".gif"}


def _pil_to_qpixmap(pil_img: Image.Image) -> QPixmap:
    rgba = ImageOps.exif_transpose(pil_img).convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimg = QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


class ImageViewWidget(QWidget):
    """Displays the loaded photograph, exclusion masks, and supports eyedropper picking."""

    imageDropped = Signal(str)
    colorPicked = Signal(object)
    pickingCancelled = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._source_image: Image.Image | None = None
        self._pixmap: QPixmap | None = None
        self._preview_base_image: QImage | None = None
        self._masked_pixmap: QPixmap | None = None
        self._cached_mask: Image.Image | None = None
        self._show_mask = False
        self._picking_mode = False
        self._hover_pos: QPoint | None = None
        self._hover_rgb: RGB | None = None
        tile = QPixmap(16, 16)
        tile.fill(QColor("#f3f4f6"))
        painter = QPainter(tile)
        for offset in (0, 8):
            painter.fillRect(offset, offset, 8, 8, QColor("#d8dbe0"))
        painter.end()
        self._checkerboard = QBrush(tile)
        self.setAcceptDrops(True)
        self.setMinimumSize(280, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def has_image(self) -> bool:
        return self._pixmap is not None and not self._pixmap.isNull()

    @property
    def picking_mode(self) -> bool:
        return self._picking_mode

    def set_picking_mode(self, active: bool) -> None:
        enabled = bool(active) and self.has_image()
        self._picking_mode = enabled
        self.setMouseTracking(enabled)
        self.setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)
        if not enabled:
            self._hover_pos = None
            self._hover_rgb = None
        self.update()

    def set_pil_image(self, image: Image.Image | None) -> None:
        if image is not None:
            oriented = ImageOps.exif_transpose(image)
            self._source_image = oriented.convert("RGB")
            self._pixmap = _pil_to_qpixmap(oriented)
        else:
            self._source_image = None
            self._pixmap = None
        self._preview_base_image = None
        self._masked_pixmap = None
        self._cached_mask = None
        self._show_mask = False
        if image is None:
            self.set_picking_mode(False)
        else:
            self.update()

    def show_keep_mask(self, mask: Image.Image | None) -> None:
        self._show_mask = mask is not None
        if mask is not None and self._pixmap is not None and mask is not self._cached_mask:
            if self._preview_base_image is None:
                preview = self._pixmap
                if max(preview.width(), preview.height()) > 1400:
                    preview = preview.scaled(
                        1400, 1400, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                self._preview_base_image = preview.toImage()
            size = (self._preview_base_image.width(), self._preview_base_image.height())
            alpha = mask.resize(size, Image.Resampling.NEAREST).tobytes()
            layer = QImage(alpha, *size, size[0], QImage.Format.Format_Alpha8)
            image = self._preview_base_image.copy()
            image.setAlphaChannel(layer)
            self._masked_pixmap = QPixmap.fromImage(image)
            self._cached_mask = mask
        self.update()

    def clear(self) -> None:
        self.set_pil_image(None)

    def _image_rect(self) -> QRect:
        if self._pixmap is None or self._pixmap.isNull():
            return QRect()
        inner = self.rect().adjusted(10, 10, -10, -10)
        if inner.width() <= 0 or inner.height() <= 0:
            return QRect()
        scaled_size = self._pixmap.size().scaled(inner.size(), Qt.AspectRatioMode.KeepAspectRatio)
        x = inner.x() + (inner.width() - scaled_size.width()) // 2
        y = inner.y() + (inner.height() - scaled_size.height()) // 2
        return QRect(x, y, scaled_size.width(), scaled_size.height())

    def sample_color_at(self, pos: QPoint | QPointF) -> RGB | None:
        if self._source_image is None:
            return None
        dest = self._image_rect()
        pt = pos.toPoint() if isinstance(pos, QPointF) else pos
        if dest.isEmpty() or not dest.contains(pt):
            return None
        fx = (pt.x() - dest.x()) / dest.width()
        fy = (pt.y() - dest.y()) / dest.height()
        ix = max(0, min(self._source_image.width - 1, int(fx * self._source_image.width)))
        iy = max(0, min(self._source_image.height - 1, int(fy * self._source_image.height)))
        r, g, b = self._source_image.getpixel((ix, iy))
        return (int(r), int(g), int(b))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._picking_mode:
            self._hover_pos = event.position().toPoint()
            self._hover_rgb = self.sample_color_at(event.position())
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._picking_mode:
            self._hover_pos = None
            self._hover_rgb = None
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._picking_mode:
            if event.button() == Qt.MouseButton.LeftButton:
                rgb = self.sample_color_at(event.position())
                if rgb is not None:
                    self.colorPicked.emit(rgb)
                    event.accept()
                    return
            elif event.button() == Qt.MouseButton.RightButton:
                self.pickingCancelled.emit()
                event.accept()
                return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if self._picking_mode and event.key() == Qt.Key.Key_Escape:
            self.pickingCancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in _SUPPORTED_EXTENSIONS:
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        for url in event.mimeData().urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if Path(path).suffix.lower() in _SUPPORTED_EXTENSIONS:
                    self.imageDropped.emit(path)
                    event.acceptProposedAction()
                    return
        event.ignore()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = self.rect().adjusted(4, 4, -4, -4)
        painter.fillRect(rect, QColor(242, 244, 247))
        if self._picking_mode:
            painter.setPen(QPen(QColor("#2E6CDC"), 2.0))
        else:
            painter.setPen(QPen(QColor(210, 214, 222), 1.0))
        painter.drawRect(rect)

        if self._pixmap is None or self._pixmap.isNull():
            painter.setPen(QColor(115, 122, 134))
            painter.drawText(
                rect.adjusted(16, 16, -16, -16),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Load a photograph or drag & drop an image here",
            )
            return

        destination = self._image_rect()
        preview = self._masked_pixmap if self._show_mask and self._masked_pixmap else self._pixmap
        scaled = preview.scaled(
            destination.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        if self._show_mask:
            painter.fillRect(destination, self._checkerboard)
        painter.drawPixmap(destination, scaled)

        if self._picking_mode and self._hover_pos is not None and self._hover_rgb is not None:
            pill_w, pill_h = 96, 26
            px = self._hover_pos.x() + 14
            py = self._hover_pos.y() + 14
            if px + pill_w > self.width() - 4:
                px = self._hover_pos.x() - pill_w - 10
            if py + pill_h > self.height() - 4:
                py = self._hover_pos.y() - pill_h - 10
            px = max(4, min(self.width() - pill_w - 4, px))
            py = max(4, min(self.height() - pill_h - 4, py))

            pill_rect = QRect(px, py, pill_w, pill_h)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(QColor(24, 28, 36, 230))
            painter.setPen(QPen(QColor(255, 255, 255, 80), 1.0))
            painter.drawRoundedRect(pill_rect, 6, 6)

            swatch_rect = QRect(px + 6, py + 6, 14, 14)
            painter.setBrush(QColor(*self._hover_rgb))
            painter.setPen(QPen(QColor(255, 255, 255, 180), 1.0))
            painter.drawRoundedRect(swatch_rect, 3, 3)

            painter.setPen(QColor(255, 255, 255))
            font = QFont("Menlo", 10)
            font.setStyleHint(QFont.StyleHint.Monospace)
            painter.setFont(font)
            painter.drawText(
                QRect(px + 25, py, pill_w - 29, pill_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                rgb_to_hex(self._hover_rgb),
            )
