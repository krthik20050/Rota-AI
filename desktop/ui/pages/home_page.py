"""Activation-first Home. No audio or model work runs on this page."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QTextEdit, QVBoxLayout, QWidget

from ui.components.hub import button, label, section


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
        layout.setSpacing(24)
        layout.addWidget(label("Your voice, at your cursor.", "PageTitle"))
        layout.addWidget(
            label("Speak in the app you're already using. Rota takes care of the typing.")
        )
        activation, body = section()
        activation.setObjectName("ActivationSection")
        self._status_compact = label("Checking readiness…", "StatusIndicator")
        body.addWidget(self._status_compact)
        body.addWidget(label("A little less typing.", "SectionHeading"))
        shortcut_row = QHBoxLayout()
        self.shortcut_label = label("F9", "ShortcutKey")
        self.shortcut_label.setWordWrap(False)
        shortcut_row.addWidget(self.shortcut_label)
        self.mode_label = label("Press to start. Press again to finish.")
        shortcut_row.addWidget(self.mode_label, 1)
        body.addLayout(shortcut_row)
        body.addWidget(
            label(
                "1  Place your cursor in a text field.\n2  Activate Rota and speak naturally.\n3  Finish speaking. Your text appears there.",
                "ShortcutHint",
            )
        )
        actions = QHBoxLayout()
        self.start_button = button("Start dictation", self._activate, primary=True)
        actions.addWidget(self.start_button)
        actions.addWidget(button("Change shortcut", self.settings_requested.emit))
        actions.addStretch()
        body.addLayout(actions)
        body.addWidget(
            label(
                "For another app, use your shortcut or the Rota Bar to keep its text field selected.",
                "ShortcutHint",
            )
        )
        self.practice_field = QTextEdit()
        self.practice_field.setPlaceholderText(
            "Try a sentence here, or use your shortcut in another app."
        )
        self.practice_field.setAccessibleName("Practice dictation field")
        self.practice_field.setFixedHeight(72)
        body.addWidget(self.practice_field)
        layout.addWidget(activation)
        self.notice, notice_layout = section()
        self.notice.setObjectName("InlineNotice")
        self.notice_text = label("", "Subtitle")
        notice_layout.addWidget(self.notice_text)
        notice_layout.addWidget(button("Open Settings", self.settings_requested.emit))
        self.notice.hide()
        layout.addWidget(self.notice)
        heading = QHBoxLayout()
        heading.addWidget(label("Recent dictations", "SectionHeading"))
        heading.addStretch()
        heading.addWidget(button("View history", self.history_requested.emit))
        layout.addLayout(heading)
        self.recent_text = label("Your first dictation will appear here. Try a short sentence.")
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
        if not self._recording:
            self.practice_field.setFocus()
        (self.stop_requested if self._recording else self.start_requested).emit()

    def update_status(self, text, color, compact_style=""):
        self._status_compact.setText(text)
        self._status_compact.setStyleSheet(f"color: {color}; font-weight: 600;")
        self._recording = "Recording" in text or "Listening" in text
        processing = "Processing" in text or "Transcribing" in text
        self.start_button.setText("Finish dictation" if self._recording else "Start dictation")
        self.start_button.setEnabled(self._enabled and not processing)

    def set_notice(self, text):
        self.notice_text.setText(text)
        self.notice.setVisible(bool(text))

    def set_recording_enabled(self, enabled, reason=""):
        self._enabled = enabled
        self.start_button.setEnabled(enabled)
        self.start_button.setToolTip(reason if not enabled else "Start recording in Rota")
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
