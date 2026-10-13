"""
Semi-circle speedometer widget for words-today visualization.
"""

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ui.styles.tokens import COLORS


class SpeedometerWidget(QWidget):
    """Paints a semi-circle arc speedometer with value + label."""

    def __init__(self, max_value: int = 10000, parent=None):
        super().__init__(parent)
        self._value = 0
        self._display_value = 0
        self._max = max_value
        self._anim = None
        self.reduced_motion = False
        self.setFixedSize(220, 130)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

    @Property(int)
    def display_value(self) -> int:
        return self._display_value

    @display_value.setter
    def display_value(self, v: int):
        self._display_value = max(0, min(int(v), self._max))
        self.update()

    def set_value(self, v: int):
        """Instant update — used by periodic metrics refresh (non-insights)."""
        self._value = min(int(v), self._max)
        if self._anim and self._anim.state() == QPropertyAnimation.State.Running:
            return  # don't interrupt a running animation
        self._display_value = self._value
        self.update()

    def set_value_animated(self, v: int, duration: int = 950):
        """Sweep arc from 0 to v with ease-out cubic — called on page entry."""
        self._value = min(int(v), self._max)
        if self._anim and self._anim.state() == QPropertyAnimation.State.Running:
            self._anim.stop()
        if self.reduced_motion:
            self.set_value(v)
            return
        self._display_value = 0  # always start arc from zero
        anim = QPropertyAnimation(self, b"display_value", self)
        anim.setStartValue(0)
        anim.setEndValue(self._value)
        anim.setDuration(duration)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start()
        self._anim = anim

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        r = min(w // 2, h) - 14
        cx, cy = w // 2, h - 8

        rect = QRectF(cx - r, cy - r, r * 2, r * 2)
        pct = min(1.0, self._display_value / max(1, self._max))

        # Track (left→right clockwise = negative span in Qt)
        pen = QPen(QColor(COLORS["surface_secondary"]), 13)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 180 * 16, -180 * 16)

        # Filled arc — any progress shows. A ~4° minimum sliver keeps tiny
        # values (e.g. 43 of 10,000 daily words = 0.4%) visibly on the gauge
        # instead of rounding away to an invisible sub-degree arc.
        if pct > 0.0:
            sweep = -max(4 * 16, int(pct * 180 * 16))
            pen = QPen(QColor(COLORS["accent"]), 13)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, 180 * 16, sweep)

        # Value text — monospace for data feel
        p.setPen(QColor(COLORS["text_primary"]))
        f = QFont("Courier New", 22)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.drawText(
            QRectF(0, cy - r * 0.72, w, r * 0.48),
            Qt.AlignmentFlag.AlignCenter,
            f"{self._display_value:,}",
        )

        # Sub-label
        p.setPen(QColor(COLORS["text_tertiary"]))
        p.setFont(QFont("Segoe UI", 10))
        p.drawText(
            QRectF(0, cy - r * 0.26, w, r * 0.26), Qt.AlignmentFlag.AlignCenter, "words today"
        )
