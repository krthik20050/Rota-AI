"""Small reusable primitives for native Hub pages."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout

from ui.styles.tokens import COLORS


def label(text, role="Subtitle", parent=None):
    widget = QLabel(text, parent)
    widget.setObjectName(role)
    widget.setWordWrap(True)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def button(text, callback=None, primary=False):
    widget = QPushButton(text)
    widget.setObjectName("PrimaryButton" if primary else "SecondaryButton")
    widget.setAccessibleName(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if callback:
        widget.clicked.connect(callback)
    return widget


def section(parent=None):
    frame = QFrame(parent)
    frame.setObjectName("Section")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(24, 24, 24, 24)
    layout.setSpacing(12)
    return frame, layout


def navigation_icon(kind):
    """Original outline symbols painted at 2x for crisp desktop icons."""
    pixmap = QPixmap(40, 40)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(2)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(COLORS["text_secondary"]), 1.5))
    if kind == "home":
        painter.drawLine(3, 9, 10, 3)
        painter.drawLine(10, 3, 17, 9)
        painter.drawRect(5, 9, 10, 8)
    elif kind == "history":
        painter.drawEllipse(3, 3, 14, 14)
        painter.drawLine(10, 6, 10, 10)
        painter.drawLine(10, 10, 14, 12)
    elif kind == "dictionary":
        painter.drawRoundedRect(4, 3, 12, 14, 1, 1)
        painter.drawLine(7, 3, 7, 17)
        painter.drawLine(10, 7, 14, 7)
    elif kind == "snippets":
        painter.drawRoundedRect(3, 4, 14, 12, 2, 2)
        painter.drawLine(6, 8, 14, 8)
        painter.drawLine(6, 12, 11, 12)
    elif kind == "insights":
        for x, top in ((4, 12), (9, 8), (14, 4)):
            painter.drawLine(x, top, x, 17)
    else:
        painter.drawEllipse(3, 3, 14, 14)
        painter.drawEllipse(8, 8, 4, 4)
    painter.end()
    return QIcon(pixmap)
