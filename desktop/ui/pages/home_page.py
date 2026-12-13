"""Activation-first Home. No audio or model work runs on this page."""

import math

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QTextEdit, QVBoxLayout, QWidget

from ui.components.hub import button, label, section
from ui.components.recovery_panel import RecoveryPanel


class VoiceMark(QWidget):
    """Sound envelope beside the dictation shortcut."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(156, 48)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            for i in range(31):
                envelope = math.sin(math.pi * i / 30)
                h = 3 + envelope * (10 + 30 * abs(math.sin(i * 0.49) * math.cos(i * 0.21)))
                painter.setBrush(QColor(90 + i * 2, 67 + i * 3, 206 + i))
                painter.drawRoundedRect(QRectF(5 * i, 24 - h / 2, 3, h), 1.5, 1.5)


class HomePage(QWidget):
    settings_requested = Signal()
    history_requested = Signal()
    start_requested = Signal()
    stop_requested = Signal()

    def __init__(self, history_manager, ai_processor, config, parent=None):
        super().__init__(parent)
        self.history_manager = history_manager
        self.ai_processor = ai_processor
        self._config = config
        self._recording = False
        self._enabled = True
        self._practice_chosen = False
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("PageContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(17)
        layout.addWidget(label("Voice typing", "PageTitle"))
        self.recovery_panel = RecoveryPanel()
        layout.addWidget(self.recovery_panel)
        activation, body = section()
        activation.setObjectName("ActivationSection")
        self._status_compact = label("Checking readiness…", "StatusIndicator")
        body.addWidget(self._status_compact)
        shortcut_row = QHBoxLayout()
        self.shortcut_label = label("F9", "ShortcutKey")
        self.shortcut_label.setWordWrap(False)
        shortcut_row.addWidget(self.shortcut_label)
        self.mode_label = label("Press to start. Press again to finish.")
        shortcut_row.addWidget(self.mode_label, 1)
        shortcut_row.addWidget(VoiceMark())
        body.addLayout(shortcut_row)
        actions = QHBoxLayout()
        self.practice_toggle = button("Practice here")
        self.practice_toggle.setCheckable(True)
        self.practice_toggle.toggled.connect(self._toggle_practice)
        actions.addWidget(self.practice_toggle)
        actions.addWidget(button("Change shortcut", self.settings_requested.emit))
        actions.addStretch()
        body.addLayout(actions)
        self.practice_area = QWidget()
        practice_layout = QVBoxLayout(self.practice_area)
        practice_layout.setContentsMargins(0, 0, 0, 0)
        self.practice_field = QTextEdit()
        self.practice_field.setPlaceholderText("Say a sentence. Your practice text appears here.")
        self.practice_field.setAccessibleName("Practice dictation field")
        self.practice_field.setFixedHeight(72)
        practice_layout.addWidget(self.practice_field)
        self.start_button = button("Try dictation here", self._activate, primary=True)
        practice_layout.addWidget(self.start_button, 0, Qt.AlignmentFlag.AlignLeft)
        body.addWidget(self.practice_area)
        layout.addWidget(activation)
        self.notice, notice_layout = section()
        self.notice.setObjectName("InlineNotice")
        self.notice_text = label("", "Subtitle")
        notice_layout.addWidget(self.notice_text)
        notice_layout.addWidget(button("Open Settings", self.settings_requested.emit))
        self.notice.hide()
        layout.addWidget(self.notice)
        heading = QHBoxLayout()
        heading.addWidget(label("Last dictation", "SectionHeading"))
        heading.addStretch()
        heading.addWidget(button("View history", self.history_requested.emit))
        layout.addLayout(heading)
        self.recent_text = label("Your first dictation will appear here. Try a short sentence.")
        self.recent_text.setObjectName("LatestText")
        self.recent_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.recent_text)
        self.copy_button = button("Copy latest", self._copy_latest)
        self.copy_button.hide()
        layout.addWidget(self.copy_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.usage_label = label("", "ShortcutHint")
        layout.addWidget(self.usage_label)
        layout.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll)
        self.refresh_config()
        self.refresh_history()

    def _toggle_practice(self, visible):
        self._practice_chosen = True
        self.practice_area.setVisible(visible)
        self.practice_toggle.setText("Hide practice" if visible else "Practice here")

    def refresh_config(self):
        hotkey = self._config.get("hotkey", "f9") if self._config else "f9"
        self.shortcut_label.setText(str(hotkey).replace("+", " + ").title())
        mode = self._config.get("hotkey_mode", "toggle") if self._config else "toggle"
        self.mode_label.setText(
            "Hold to speak. Release to finish."
            if mode == "hold"
            else "Press to start. Press again to finish."
        )

    def _activate(self):
        self._practice_chosen = True
        if not self._recording:
            self.practice_field.setFocus()
        (self.stop_requested if self._recording else self.start_requested).emit()

    def update_status(self, text, color, compact_style=""):
        self._status_compact.setText(text)
        self._status_compact.setStyleSheet(f"color: {color}; font-weight: 600;")
        self._recording = "Recording" in text or "Listening" in text
        processing = "Processing" in text or "Transcribing" in text
        self.start_button.setText("Finish practice" if self._recording else "Try dictation here")
        self.start_button.setEnabled(self._enabled and not processing)

    def set_notice(self, text):
        self.notice_text.setText(text)
        self.notice.setVisible(bool(text))

    def set_recording_enabled(self, enabled, reason=""):
        self._enabled = enabled
        self.start_button.setEnabled(enabled)
        self.start_button.setToolTip(reason if not enabled else "Start recording in Rota")
        if enabled and self.notice_text.text() == "The speech model is loading.":
            self.set_notice("")
        if not enabled and reason:
            self.set_notice(reason)

    def refresh_history(self, highlight_latest=False):
        entries = self.history_manager.get_entries() if self.history_manager else []
        self._latest = (entries[0][3] or entries[0][2] or "") if entries else ""
        self.recent_text.setText(
            self._latest[:320] + ("…" if len(self._latest) > 320 else "")
            if entries
            else "Your first dictation will appear here. Try a short sentence."
        )
        self.copy_button.setVisible(bool(self._latest))
        if not self._practice_chosen:
            self.practice_toggle.blockSignals(True)
            self.practice_toggle.setChecked(not entries)
            self.practice_toggle.blockSignals(False)
            self.practice_area.setVisible(not entries)
            self.practice_toggle.setText("Hide practice" if not entries else "Practice here")

    def _copy_latest(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self._latest)
        self.copy_button.setText("Copied")
        QTimer.singleShot(1200, self, lambda: self.copy_button.setText("Copy latest"))

    def update_stats(self, wpm, words_today, lifetime_words):
        self.usage_label.setText(f"{words_today:,} words dictated today" if words_today else "")

    def set_history_font(self, font):
        self.recent_text.setFont(font)
