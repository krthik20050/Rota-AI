"""Small reusable primitives for native Hub pages."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout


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
    icons = {
        "Practice here": "mic",
        "Copy latest": "copy",
        "Copy": "copy",
        "Change shortcut": "keyboard",
        "View history": "history",
        "Refresh": "refresh",
        "Try dictation here": "mic",
        "Start practice": "mic",
        "Continue": "arrow",
        "Back": "back",
        "Open Settings": "settings",
    }
    if text in icons:
        widget.setIcon(action_icon(icons[text], primary))
        widget.setIconSize(QSize(18, 18))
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


def rota_mark():
    """A small voice mark for the title bar, independent of the launcher icon."""
    from ui.styles.tokens import COLORS

    mark = QPixmap(72, 72)
    mark.setDevicePixelRatio(3)
    mark.fill(Qt.GlobalColor.transparent)
    with QPainter(mark) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(COLORS["action"]))
        painter.drawEllipse(0, 0, 24, 24)
        pen = QPen(QColor(COLORS["action_text"]), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        for x, half in zip((6, 9, 12, 15, 18), (1, 4, 6, 3, 1), strict=True):
            painter.drawLine(x, 12 - half, x, 12 + half)
    return mark


def navigation_icon(kind):
    """Original outline symbols painted at 2x for crisp desktop icons."""
    pixmap = QPixmap(40, 40)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(2)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#f9f0e3"), 1.5))
    if kind == "help":
        painter.drawEllipse(2, 2, 16, 16)
        painter.drawText(0, 0, 20, 20, Qt.AlignmentFlag.AlignCenter, "?")
    elif kind == "search":
        painter.drawEllipse(3, 3, 11, 11)
        painter.drawLine(13, 13, 18, 18)
    elif kind == "settings":
        painter.drawEllipse(4, 4, 12, 12)
        painter.drawEllipse(8, 8, 4, 4)
        painter.translate(10, 10)
        for _ in range(8):
            painter.drawLine(0, 6, 0, 9)
            painter.rotate(45)
    elif kind == "home":
        painter.drawLine(3, 9, 10, 3)
        painter.drawLine(10, 3, 17, 9)
        painter.drawRect(5, 9, 10, 8)
    elif kind == "history":
        painter.drawEllipse(3, 3, 14, 14)
        painter.drawLine(10, 6, 10, 10)
        painter.drawLine(10, 10, 14, 12)
    elif kind == "dictionary":
        for x in [2, 10]:
            painter.drawRoundedRect(x, 3, 8, 14, 2, 2)
    elif kind == "snippets":
        for y in [2, 9]:
            painter.drawLine(2, y + 4, 10, y)
            painter.drawLine(10, y, 18, y + 4)
            painter.drawLine(18, y + 4, 10, y + 8)
            painter.drawLine(10, y + 8, 2, y + 4)
    elif kind == "insights":
        for x, top in ((4, 12), (9, 8), (14, 4)):
            painter.drawLine(x, top, x, 17)
    else:
        painter.drawEllipse(3, 3, 14, 14)
        painter.drawEllipse(8, 8, 4, 4)
    painter.end()
    return QIcon(pixmap)


def action_icon(kind, primary=False):
    """Paint independent of the operating system's light/dark icon palette."""
    pix = QPixmap(60, 60)
    pix.fill(Qt.GlobalColor.transparent)
    pix.setDevicePixelRatio(3)
    with QPainter(pix) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#10261E" if primary else "#F4F8F7"), 1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        line = painter.drawLine
        rect = painter.drawRoundedRect
        if kind == "WinBtn":
            line(4, 10, 16, 10)
        elif kind == "MaxBtn":
            rect(4, 4, 12, 12, 2, 2)
        elif kind == "RestoreBtn":
            rect(3, 7, 10, 10, 2, 2)
            line(7, 4, 7, 3)
            line(7, 3, 17, 3)
            line(17, 3, 17, 13)
            line(17, 13, 16, 13)
        elif kind == "CloseBtn":
            line(4, 4, 16, 16)
            line(16, 4, 4, 16)
        elif kind == "mic":
            rect(7, 2, 6, 10, 3, 3)
            painter.drawArc(4, 3, 12, 12, 180 * 16, 180 * 16)
            line(10, 15, 10, 18)
        elif kind == "copy":
            rect(7, 7, 10, 11, 2, 2)
            line(4, 13, 3, 13)
            line(3, 13, 3, 3)
            line(3, 3, 12, 3)
            line(12, 3, 12, 4)
        elif kind == "keyboard":
            rect(1, 4, 18, 12, 2, 2)
            for x in (5, 8, 11, 14):
                painter.drawPoint(x, 8)
            line(7, 12, 13, 12)
        elif kind == "refresh":
            painter.drawArc(3, 3, 14, 14, 50 * 16, 277 * 16)
            line(15, 3, 15, 6)
            line(15, 6, 11, 6)
        elif kind in {"arrow", "back"}:
            x, sign = (16, 1) if kind == "arrow" else (4, -1)
            line(4, 10, 16, 10)
            line(x, 10, x - 5 * sign, 5)
            line(x, 10, x - 5 * sign, 15)
        else:
            return navigation_icon(kind)
    return QIcon(pix)
