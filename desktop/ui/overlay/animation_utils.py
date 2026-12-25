"""Animation and paint utility functions for pill overlay.

These provide finer control than QEasingCurve for specific animation scenarios,
plus standalone paint helpers extracted from PillOverlay to keep it under 500 lines.
"""

from __future__ import annotations

import math
import threading
import time
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen

# ── Easing functions ─────────────────────────────────────────────────────────


def lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation between a and b."""
    return a + (b - a) * t


def clamp(value: float, min_v: float, max_v: float) -> float:
    """Clamp value between min and max."""
    return max(min_v, min(max_v, value))


def ease_out_back(t: float, overshoot: float = 1.70158) -> float:
    """CSS cubic-bezier equivalent of OutBack. Used for width expand."""
    t -= 1
    return t * t * ((overshoot + 1) * t + overshoot) + 1


def ease_out_cubic(t: float) -> float:
    """Used for width collapse — no overshoot."""
    return 1 - (1 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    """Used for text opacity transitions."""
    if t < 0.5:
        return 4 * t * t * t
    return 1 - (-2 * t + 2) ** 3 / 2


def ease_in_cubic(t: float) -> float:
    """Used for exit animation."""
    return t * t * t


def spring_bounce(t: float) -> float:
    """Spring-like bounce for checkmark draw-on effect.

    scale 0.4 → 1.1 → 1.0 over the animation duration.
    """
    if t < 0.6:
        return 0.4 + 0.7 * ease_out_back(t / 0.6)
    elif t < 0.85:
        return 1.1 - 0.1 * ((t - 0.6) / 0.25)
    else:
        return 1.0 + 0.0 * ((t - 0.85) / 0.15)


# ── Haptic feedback ──────────────────────────────────────────────────────────


SAMPLE_RATE = 44100
_NOTES = {
    "start": (329.63, 493.88, 0.26, 0.047),
    "stop": (493.88, 329.63, 0.25, 0.04),
    "done": (392.0, 493.88, 0.20, 0.027),
    "error": (293.66, 220.0, 0.32, 0.042),
}
_play_lock = threading.Lock()


@lru_cache(maxsize=4)
def _cue(sound_type):
    """Overlapping soft notes with gradual attacks and tails that reach silence."""
    import numpy as np

    first, second, duration, level = _NOTES[sound_type]
    t = np.linspace(0, duration, round(duration * SAMPLE_RATE))

    def note(freq, delay):
        elapsed = np.maximum(t - delay, 0)
        attack = np.sin(np.minimum(elapsed / 0.035, 1) * np.pi / 2) ** 2
        decay = np.cos(elapsed / (duration - delay) * np.pi / 2) ** 3
        phase = 2 * np.pi * freq * elapsed
        return attack * decay * (np.sin(phase) + 0.09 * np.sin(2 * phase))

    return (level * (0.65 * note(first, 0) + 0.55 * note(second, 0.052))).astype(np.float32)


def play_haptic(sound_type: str) -> None:
    """Keep playback off the UI thread and avoid cutting a ringing note short."""
    if sound_type not in _NOTES:
        return

    def _play():
        if not _play_lock.acquire(blocking=False):
            return
        try:
            import sounddevice as sd

            sd.play(_cue(sound_type), SAMPLE_RATE, blocking=True)
        except Exception:
            pass
        finally:
            _play_lock.release()

    threading.Thread(target=_play, daemon=True).start()


# ── DWM transparency (Windows) ───────────────────────────────────────────────


def apply_dwm_transparency(win_id: int) -> None:
    """Extend DWM glass into entire client area — eliminates white bounding rect on Windows."""
    try:
        import ctypes
        import ctypes.wintypes

        class MARGINS(ctypes.Structure):
            _fields_ = [
                ("cxLeftWidth", ctypes.c_int),
                ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int),
                ("cyBottomHeight", ctypes.c_int),
            ]

        hwnd = ctypes.c_void_p(win_id)
        # -1 in all margins = extend glass to cover entire window
        margins = MARGINS(-1, -1, -1, -1)
        ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
    except Exception:
        pass  # Silently fall back — non-DWM systems still render correctly


def set_pill_window_region(win_id: int, width: int, height: int, radius: int) -> None:
    """
    Clip the OS window to a rounded-rect pill shape using SetWindowRgn.

    This eliminates the rectangular window frame artifact visible behind the
    rounded pill — the window physically has no corners at the OS level.
    """
    if width <= 0 or height <= 0:
        return
    try:
        import ctypes
        import ctypes.wintypes

        hwnd = ctypes.c_void_p(win_id)
        # CreateRoundRectRgn(x1, y1, x2, y2, w_ellipse, h_ellipse)
        # x1,y1 = top-left, x2,y2 = bottom-right (exclusive)
        # CreateRoundRectRgn right/bottom are exclusive — pass exact dimensions
        region = ctypes.windll.gdi32.CreateRoundRectRgn(
            0,
            0,
            width,
            height,
            radius * 2,
            radius * 2,
        )
        if region:
            ctypes.windll.user32.SetWindowRgn(hwnd, region, True)
            # SetWindowRgn takes ownership — do NOT delete the region
    except Exception:
        pass


def clear_window_region(win_id: int) -> None:
    """
    Remove the SetWindowRgn clip, restoring the window to a full rectangle.

    Used when the window is maximized — rounded corners would prevent it
    from filling the screen edge-to-edge.
    """
    try:
        import ctypes

        hwnd = ctypes.c_void_p(win_id)
        # Passing None (NULL) as the region removes the clip
        ctypes.windll.user32.SetWindowRgn(hwnd, None, True)
    except Exception:
        pass


# ── Paint helpers ────────────────────────────────────────────────────────────


def draw_background(
    painter: QPainter,
    width: float,
    height: float,
    radius: float,
    bg_color: QColor,
) -> None:
    """Draw pill background fill and subtle inner ring."""
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(bg_color)
    painter.drawRoundedRect(QRectF(0, 0, width, height), radius, radius)
    # Subtle inner ring — gives depth without an outer shadow rectangle
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
    painter.drawRoundedRect(
        QRectF(0.5, 0.5, width - 1, height - 1),
        radius - 0.5,
        radius - 0.5,
    )


def draw_idle_dot(painter: QPainter, width: float, height: float) -> None:
    """Pulsing white dot for idle state."""
    pulse = 0.30 + 0.55 * ((math.sin(time.monotonic() * (2.0 * math.pi / 2.6)) + 1.0) / 2.0)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, int(255 * pulse)))
    painter.drawEllipse(QPointF(width / 2.0, height / 2.0), 3.0, 3.0)


def draw_centered_text(
    painter: QPainter,
    text: str,
    color: QColor,
    font,
    width: float,
    height: float,
    text_opacity: float,
) -> None:
    """Draw horizontally and vertically centered text with opacity."""
    if text_opacity < 0.01:
        return
    painter.save()
    painter.setOpacity(text_opacity)
    painter.setFont(font)
    painter.setPen(color)
    metrics = QFontMetricsF(font)
    ink = metrics.tightBoundingRect(text)
    x = width / 2.0 - ink.center().x()
    y = height / 2.0 - ink.center().y()
    painter.drawText(QPointF(x, y), text)
    painter.restore()


def draw_done(
    painter: QPainter,
    font,
    width: float,
    height: float,
    done_scale: float,
    text_opacity: float,
    done_text_color: QColor,
) -> None:
    """Draw 'Done ✓' with bounce scale transform."""
    painter.save()
    cx = width / 2.0
    cy = height / 2.0
    painter.translate(cx, cy)
    painter.scale(done_scale, done_scale)
    painter.translate(-cx, -cy)
    draw_centered_text(painter, "Done \u2713", done_text_color, font, width, height, text_opacity)
    painter.restore()


def draw_recording_controls(painter: QPainter, width: float, height: float) -> None:
    """Draw cancel (✕) button left, stop (■) button right."""
    cy = height / 2.0
    btn_r = height * 0.3  # Scale button radius to pill height (~9 for HEIGHT=30)
    cx_cancel = height / 2.0
    cx_stop = width - height / 2.0

    # Cancel button background
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, 22))
    painter.drawEllipse(QPointF(cx_cancel, cy), btn_r, btn_r)
    # X lines
    off = height * 0.12  # Scale X offset to pill height (~3.6 for HEIGHT=30)
    pen = QPen(QColor(255, 255, 255, 200), 1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawLine(QPointF(cx_cancel - off, cy - off), QPointF(cx_cancel + off, cy + off))
    painter.drawLine(QPointF(cx_cancel + off, cy - off), QPointF(cx_cancel - off, cy + off))

    # Stop button (red)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(220, 48, 48))
    painter.drawEllipse(QPointF(cx_stop, cy), btn_r, btn_r)
    # Stop square icon
    sq = height * 0.23  # Scale square to pill height (~7 for HEIGHT=30)
    painter.setBrush(QColor(255, 255, 255, 245))
    r = 2.0
    painter.drawRoundedRect(QRectF(cx_stop - sq / 2, cy - sq / 2, sq, sq), r, r)
