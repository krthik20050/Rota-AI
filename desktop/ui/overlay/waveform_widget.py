"""Audio-reactive waveform bars for the pill overlay."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class WaveformWidget(QWidget):
    """Fixed-size waveform with asymmetric rise/fall smoothing."""

    BAR_COUNT = 15
    BAR_W = 2
    BAR_GAP = 2
    MIN_H = 2.0
    MAX_H = 16.0
    RISE = 0.60
    FALL = 0.26

    def __init__(self, parent=None):
        super().__init__(parent)
        self._audio_level = 0.0
        self._active = False
        self._bar_opacity = 1.0

        self._taper = 1.0 - 0.55 * np.abs(np.linspace(-1.0, 1.0, self.BAR_COUNT))
        self._targets = np.full(self.BAR_COUNT, self.MIN_H, dtype=np.float64)
        self._display = np.full(self.BAR_COUNT, self.MIN_H, dtype=np.float64)

        self._rising = np.zeros(self.BAR_COUNT, dtype=bool)
        self._delta = np.zeros(self.BAR_COUNT, dtype=np.float64)
        self._speed = np.zeros(self.BAR_COUNT, dtype=np.float64)

        total_w = self.BAR_COUNT * self.BAR_W + (self.BAR_COUNT - 1) * self.BAR_GAP
        self.setFixedSize(total_w, int(self.MAX_H) + 4)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    def set_audio_level(self, level: float) -> None:
        self._audio_level = max(0.0, min(1.0, float(level)))
        if self._active and self._timer.isActive():
            # Each microphone frame pushes one sample through the envelope.
            self._targets[:-1] = self._targets[1:]
            self._targets[-1] = self.MIN_H + self._audio_level * (self.MAX_H - self.MIN_H)

    def set_active(self, active: bool) -> None:
        self._active = active
        self._targets.fill(self.MIN_H)
        self._display.fill(self.MIN_H)

    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start(33)

    def stop(self) -> None:
        self._timer.stop()
        self._audio_level = 0.0
        self._targets.fill(self.MIN_H)
        self._display.fill(self.MIN_H)
        self.update()

    def set_bar_opacity(self, opacity: float) -> None:
        self._bar_opacity = max(0.0, min(1.0, float(opacity)))
        self.update()

    def _tick(self) -> None:
        if not self.isVisible() or self._bar_opacity <= 0.01:
            return

        if np.max(np.abs(self._targets - self._display)) < 0.03:
            return
        np.greater(self._targets, self._display, out=self._rising)
        np.subtract(self._targets, self._display, out=self._delta)
        np.multiply(self._rising, self.RISE - self.FALL, out=self._speed)
        self._speed += self.FALL
        np.multiply(self._speed, self._delta, out=self._delta)
        self._display += self._delta
        self.update()

    def paintEvent(self, event) -> None:
        if self._bar_opacity < 0.01:
            return

        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setOpacity(self._bar_opacity)

            painter.setPen(Qt.PenStyle.NoPen)

            cy = self.height() / 2.0
            for i, amplitude in enumerate(self._display):
                h = self.MIN_H + (amplitude - self.MIN_H) * self._taper[i]
                painter.setBrush(QColor("#79EAB9"))
                x = i * (self.BAR_W + self.BAR_GAP)
                y = cy - h / 2.0
                painter.drawRoundedRect(QRectF(x, y, self.BAR_W, float(h)), 1.5, 1.5)
        finally:
            painter.end()
