"""Compact nonactivating Rota Bar for dictation and recovery."""

from __future__ import annotations

import sys

from PySide6.QtCore import QPointF, QRect, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from ui.overlay.animation_utils import (
    apply_dwm_transparency,
    draw_background,
    draw_centered_text,
    draw_recording_controls,
    play_haptic,
    set_pill_window_region,
)
from ui.overlay.pill_state import OUTCOME_PRESENTATION, PillOutcome, PillState
from ui.overlay.waveform_widget import WaveformWidget


class PillOverlay(QWidget):
    """A persistent, movable control that never takes keyboard focus."""

    hidden_after_exit = Signal()
    cancel_requested = Signal()
    stop_requested = Signal()
    start_requested = Signal()
    recovery_requested = Signal()
    HEIGHT = 26
    RADIUS = 13
    MARGIN_BOTTOM = 20
    STATE_WIDTHS = {
        PillState.IDLE: 52,
        PillState.RECORDING: 106,
        PillState.TRANSCRIBING: 54,
        PillState.PROCESSING: 54,
        PillState.DONE: 64,
        PillState.ERROR: 110,
    }
    BG_COLOR = QColor("#151727")
    TEXT_COLOR = QColor("#FAFAFF")
    DONE_TEXT_COLOR = QColor("#A8D6C0")
    ERROR_TEXT_COLOR = QColor("#F2C29C")

    def __init__(self):
        super().__init__()
        self._outcome: PillOutcome | None = None
        self._hands_free = True
        self._idle_visible = True
        self._state = PillState.IDLE
        self._entry_scale = self._exit_scale = 1.0
        self._audio_level = 0.0
        self._partial_text = ""
        self._outcome_text = "Inserted"
        self._text_opacity = 1.0
        self._reduced_motion = False
        self._custom_pos: tuple[int, int] | None = None
        self._drag_offset: QPointF | None = None
        self._dragging = False
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedHeight(self.HEIGHT)
        self.setAccessibleName("Rota Bar")
        self._font = QFont("Segoe UI", 10)
        self._font.setWeight(QFont.Weight.Medium)
        self._waveform = WaveformWidget(self)
        self._waveform.hide()
        self._done_timer = QTimer(self)
        self._done_timer.setSingleShot(True)
        self._done_timer.timeout.connect(lambda: self.set_state(PillState.IDLE))
        self._ellipsis_timer = QTimer(self)
        self._ellipsis_timer.setInterval(240)
        self._ellipsis_timer.timeout.connect(self._tick_ellipsis)
        self._ellipsis_index = 0
        self._ellipsis_frames = (0, 1, 2, 1)
        self._position_on_screen(self.STATE_WIDTHS[PillState.IDLE])
        self._sync_waveform_geometry()
        self._update_accessibility()

    def _screen_geometry(self):
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        return screen.availableGeometry() if screen else None

    def _target_rect(self, width: int) -> QRect:
        if self._custom_pos is None:
            geo = self._screen_geometry()
            if geo is None:
                return QRect(self.x(), self.y(), width, self.HEIGHT)
            return QRect(
                geo.center().x() - width // 2,
                geo.bottom() - self.HEIGHT - self.MARGIN_BOTTOM,
                width,
                self.HEIGHT,
            )
        x, y = self._custom_pos
        screen = QApplication.screenAt(QPointF(x, y).toPoint()) or QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = max(geo.left(), min(x, geo.right() - width + 1))
            y = max(geo.top(), min(y, geo.bottom() - self.HEIGHT + 1))
        self._custom_pos = (x, y)
        return QRect(x, y, width, self.HEIGHT)

    def _position_on_screen(self, width=None):
        self.setGeometry(self._target_rect(width or self.width()))

    def _sync_waveform_geometry(self):
        if hasattr(self, "_waveform"):
            self._waveform.move(
                (self.width() - self._waveform.width()) // 2,
                (self.height() - self._waveform.height()) // 2,
            )

    def _apply_pill_region(self):
        if sys.platform == "win32":
            dpr = self.devicePixelRatio()
            set_pill_window_region(
                int(self.winId()),
                int(self.width() * dpr),
                int(self.height() * dpr),
                int(self.RADIUS * dpr),
            )

    def resizeEvent(self, event):
        self._sync_waveform_geometry()
        super().resizeEvent(event)
        self._apply_pill_region()

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == "win32":
            apply_dwm_transparency(int(self.winId()))
            self._apply_pill_region()

    @Slot(float)
    def on_audio_level(self, raw_rms):
        amplified = min(1.0, max(0.0, float(raw_rms)) * 18.0)
        self._audio_level = self._audio_level * 0.6 + amplified * 0.4
        self._waveform.set_audio_level(self._audio_level)

    def get_state(self):
        return self._state

    def set_state(self, state):
        if state == self._state:
            return
        old = self._state
        self._state = state
        self._done_timer.stop()
        self._ellipsis_timer.stop()
        self._text_opacity = 1.0
        self._waveform.stop()
        self._audio_level = 0.0
        self._waveform.set_active(state == PillState.RECORDING)
        self._waveform.set_bar_opacity(1.0 if state == PillState.RECORDING else 0.0)
        self._waveform.setVisible(state == PillState.RECORDING)
        if state == PillState.RECORDING:
            self._partial_text = ""
            if not self._reduced_motion:
                self._waveform.start()
            play_haptic("start")
        elif state in (PillState.TRANSCRIBING, PillState.PROCESSING):
            if old == PillState.RECORDING:
                play_haptic("stop")
            if not self._reduced_motion:
                self._ellipsis_timer.start()
        elif state == PillState.DONE:
            play_haptic("done")
            self._done_timer.start(1400)
        elif state == PillState.ERROR:
            self._done_timer.start(6500)
        else:
            self._partial_text = ""
            self._outcome = None
        self._update_accessibility()
        self._position_on_screen(self._content_width())
        self.update()

        if state == PillState.IDLE and not self._idle_visible:
            self.hide()

    def _content_width(self):
        width = self.STATE_WIDTHS[self._state]
        if self._state in (PillState.DONE, PillState.ERROR):
            text = self._outcome_text if self._state == PillState.DONE else self._partial_text
            width = max(width, QFontMetrics(self._font).horizontalAdvance(text) + 32)
        return width

    def _tick_ellipsis(self):
        self._ellipsis_index = (self._ellipsis_index + 1) % 4
        self.update()

    def set_reduced_motion(self, enabled):
        self._reduced_motion = bool(enabled)
        if enabled:
            self._waveform.stop()
            self._ellipsis_timer.stop()
            self._position_on_screen(self._content_width())
        elif self._state == PillState.RECORDING:
            self._waveform.start()
        self.update()

    def show_overlay(self):
        if self._state == PillState.IDLE and not self._idle_visible:
            self.hide()
            return
        self._position_on_screen(self._content_width())
        self.setWindowOpacity(1.0)
        self.show()

    def set_idle_visible(self, visible):
        self._idle_visible = bool(visible)
        if self._state == PillState.IDLE:
            if visible:
                self.show_overlay()
            else:
                self.hide_overlay()

    def hide_overlay(self):
        self._waveform.stop()
        self._ellipsis_timer.stop()
        self._done_timer.stop()
        self.hide()
        self.hidden_after_exit.emit()

    def _clear_drag(self):
        self._drag_offset = None
        self._dragging = False

    def mousePressEvent(self, event):
        x = event.position().x()
        if self._state == PillState.RECORDING and x <= self.HEIGHT:
            self.cancel_requested.emit()
        elif self._state == PillState.RECORDING and x >= self.width() - self.HEIGHT:
            self.stop_requested.emit()
        else:
            self._drag_offset = event.position()
            self._dragging = False
        event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is None:
            return
        delta = event.position() - self._drag_offset
        if not self._dragging and abs(delta.x()) + abs(delta.y()) < 8:
            return
        self._dragging = True
        pos = event.globalPosition().toPoint() - self._drag_offset.toPoint()
        self._custom_pos = (pos.x(), pos.y())
        self.setGeometry(self._target_rect(self.width()))
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._drag_offset is not None and not self._dragging:
            if self._state == PillState.IDLE:
                self.start_requested.emit()
            elif self._state == PillState.ERROR:
                self.recovery_requested.emit()
            elif self._state in (PillState.PROCESSING, PillState.TRANSCRIBING):
                self.cancel_requested.emit()
        self._clear_drag()
        event.accept()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            draw_background(painter, self.width(), self.height(), self.RADIUS, self.BG_COLOR)
            self._draw_content(painter)
        finally:
            painter.end()

    def _draw_content(self, painter):
        color = self.TEXT_COLOR
        if self._state == PillState.RECORDING:
            draw_recording_controls(painter, self.width(), self.height())
            return
        if self._state == PillState.IDLE:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#B8ACFF"))
            for i, height in enumerate((4, 8, 14, 9, 5)):
                painter.drawRoundedRect(
                    self.width() // 2 + (i - 2) * 5 - 1,
                    (self.height() - height) // 2,
                    3,
                    height,
                    1.5,
                    1.5,
                )
            return
        elif self._state in (PillState.TRANSCRIBING, PillState.PROCESSING):
            painter.setPen(Qt.PenStyle.NoPen)
            for i in range(3):
                active = self._reduced_motion or self._ellipsis_frames[self._ellipsis_index] == i
                painter.setBrush(QColor("#D7CFFF" if active else "#716B91"))
                painter.drawEllipse(
                    QPointF(self.width() / 2 + 8 * (i - 1), self.height() / 2), 2, 2
                )
            return
        elif self._state == PillState.DONE:
            text, color = self._outcome_text, self.DONE_TEXT_COLOR
        else:
            text, color = self._truncated_partial_text() or "Check Hub", self.ERROR_TEXT_COLOR
        draw_centered_text(painter, text, color, self._font, self.width(), self.height(), 1.0)

    def set_partial_text(self, text):
        self._partial_text = (text or "").strip()
        self.update()

    def _truncated_partial_text(self):
        return (
            self._partial_text if len(self._partial_text) <= 32 else self._partial_text[:29] + "..."
        )

    def _update_accessibility(self):
        mode = "Hands-free" if self._hands_free else "Hold to talk"
        labels = {
            PillState.IDLE: "Ready to dictate",
            PillState.RECORDING: "Listening",
            PillState.TRANSCRIBING: "Transcribing",
            PillState.PROCESSING: "Refining transcript",
            PillState.DONE: self._outcome_text,
            PillState.ERROR: self._partial_text or "Could not transcribe",
        }
        detail = "Click to dictate. Drag to reposition. Escape cancels."
        if self._state in (PillState.RECORDING, PillState.TRANSCRIBING, PillState.PROCESSING):
            detail = "Escape cancels. Use Stop to finish speaking. Drag to reposition."
        if self._outcome is not None and self._state in (PillState.DONE, PillState.ERROR):
            detail = OUTCOME_PRESENTATION[self._outcome][1]
            if self._state == PillState.ERROR and self._outcome != PillOutcome.INSERTION_FAILURE:
                detail += " Click to open Hub."
        self.setAccessibleName(f"Rota Bar - {labels[self._state]} - {mode}")
        self.setAccessibleDescription(detail)
        self.setToolTip(f"{mode}. {detail}")

    def set_hands_free(self, enabled: bool):
        self._hands_free = bool(enabled)
        self._update_accessibility()

    def set_text_font(self, family, pixel_size):
        self._font = QFont(str(family))
        self._font.setPixelSize(max(12, min(15, int(pixel_size))))
        self._font.setWeight(QFont.Weight.Medium)
        self._position_on_screen(self._content_width())
        self.update()

    def get_outcome(self):
        return self._outcome

    def show_outcome(self, outcome: PillOutcome, message: str | None = None):
        self._outcome = PillOutcome(outcome)
        label, _ = OUTCOME_PRESENTATION[self._outcome]
        if self._outcome in (
            PillOutcome.INSERTED,
            PillOutcome.PASTE_SENT,
            PillOutcome.CANCELLED,
            PillOutcome.NO_SPEECH,
        ):
            self._outcome_text = message or label
            self.set_state(PillState.DONE)
        else:
            self._partial_text = message or label
            self._text_opacity = 1.0
            play_haptic("error")
            self.set_state(PillState.ERROR)
        self._update_accessibility()
        self.show_overlay()

    def show_success(self, message="Inserted"):
        known = {
            "cancelled": PillOutcome.CANCELLED,
            "no speech detected": PillOutcome.NO_SPEECH,
            "sent": PillOutcome.PASTE_SENT,
        }
        self.show_outcome(known.get(message.lower(), PillOutcome.INSERTED), message)

    def show_error(self, message="Check Hub", outcome: PillOutcome | None = None):
        # Only known explicit messages classify errors. Unknown failure text is
        # a transcription failure; it never implies connectivity or permissions.
        known = {
            "saved - open hub": PillOutcome.INSERTION_FAILURE,
            "saved · open hub": PillOutcome.INSERTION_FAILURE,
            "couldn't paste · copy": PillOutcome.INSERTION_FAILURE,
            "microphone unavailable": PillOutcome.MIC_UNAVAILABLE,
            "no mic detected": PillOutcome.MIC_UNAVAILABLE,
            "permission needed": PillOutcome.PERMISSION_REQUIRED,
            "permission denied": PillOutcome.PERMISSION_REQUIRED,
            "offline": PillOutcome.OFFLINE,
            "network failure": PillOutcome.NETWORK_FAILURE,
            "connection failed": PillOutcome.NETWORK_FAILURE,
        }
        self.show_outcome(
            outcome or known.get(message.lower(), PillOutcome.TRANSCRIPTION_FAILURE), message
        )

    def show_listening(self):
        self._outcome = None
        self.set_state(PillState.RECORDING)
        self.show_overlay()
