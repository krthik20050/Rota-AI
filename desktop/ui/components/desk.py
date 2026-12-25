"""Shared photographic header with native selectable content."""

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget


class DeskBanner(QWidget):
    def __init__(self):
        super().__init__()
        root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
        self.image = QPixmap(str(root / "assets" / "desk.jpg"))
        self.setMinimumHeight(140)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(self.rect().toRectF(), 18, 18)
            painter.setClipPath(path)
            painter.fillRect(self.rect(), QColor("#101414"))
            if not self.image.isNull():
                target = self.image.size().scaled(
                    self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding
                )
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                painter.drawPixmap(
                    (self.width() - target.width()) // 2,
                    (self.height() - target.height()) // 2,
                    target.width(),
                    target.height(),
                    self.image,
                )
                painter.fillRect(self.rect(), QColor(0, 0, 0, 116))
