"""Activation-first Home. No audio or model work runs on this page."""

import math
from datetime import UTC, datetime

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.components.hub import action_icon, button, label, navigation_icon, section
from ui.components.landscape import Landscape


class VoiceMark(QWidget):
    """Sound envelope beside the dictation shortcut."""

    def __init__(self):
        super().__init__()
        self.samples = []
        self.setFixedSize(160, 62)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def clear(self):
        self.samples.clear()
        self.update()

    def push(self, level):
        if self.isVisible():
            self.samples = [*self.samples[-47:], min(1.0, max(0, level * 18))]
            self.update()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            count = max(2, self.width() // 5)
            painter.setBrush(QColor("#b9ece2"))
            for i in range(count):
                x = i / (count - 1)
                envelope = math.sin(math.pi * x) ** 1.4
                h = 4
                if self.samples:
                    pos = x * (len(self.samples) - 1)
                    j = int(pos)
                    value = self.samples[j] + (
                        self.samples[min(j + 1, len(self.samples) - 1)] - self.samples[j]
                    ) * (pos - j)
                    h = 3 + 93 * envelope * value
                painter.drawRoundedRect(QRectF(5 * i, 31 - h / 4, 2.5, h / 2), 1.2, 1.2)


class HomePage(QWidget):
    dictionary_requested = Signal()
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
        layout.setContentsMargins(16, 14, 16, 20)
        layout.setSpacing(14)
        main = layout
        self.keycap = label("", "Keycap")
        self.waveform = VoiceMark()
        self.waveform.hide()
        self.words = label("")
        activation = Landscape("Home")
        body = QVBoxLayout(activation)
        body.setContentsMargins(34, 32, 16, 28)
        body.setSpacing(6)
        self.shortcut_label = label("", "Editorial")
        body.addWidget(self.shortcut_label)
        body.addWidget(self.waveform)
        self.mode_label = label("", "BannerBody")
        body.addWidget(self.mode_label)
        self.practice_toggle = button("Try it here", primary=True)
        self.practice_toggle.setCheckable(True)
        self.practice_toggle.toggled.connect(self._toggle_practice)
        body.addWidget(self.practice_toggle, 0, Qt.AlignmentFlag.AlignLeft)
        self.practice_area = QWidget()
        practice_layout = QVBoxLayout(self.practice_area)
        practice_layout.setContentsMargins(0, 0, 0, 0)
        self.practice_field = QTextEdit()
        self.practice_field.setPlaceholderText("Say a sentence. Your practice text appears here.")
        self.practice_field.setAccessibleName("Practice dictation field")
        self.practice_field.setFixedHeight(72)
        practice_layout.addWidget(self.practice_field)
        self.start_button = button("Try dictation here", self._activate, primary=True)
        practice_actions = QHBoxLayout()
        practice_actions.addWidget(self.start_button)
        practice_actions.addWidget(self.keycap)
        practice_actions.addStretch()
        practice_layout.addLayout(practice_actions)
        main.addWidget(activation)
        main.addWidget(self.practice_area)
        self.notice, notice_layout = section()
        self.notice.setObjectName("InlineNotice")
        self.notice_text = label("", "Subtitle")
        notice_layout.addWidget(self.notice_text)
        notice_layout.addWidget(button("Open Settings", self.settings_requested.emit))
        self.notice.hide()
        main.addWidget(self.notice)
        heading = QHBoxLayout()
        heading.addWidget(label("Recent dictations", "SectionHeading"))
        heading.addStretch()
        view = button("View all ↗", self.history_requested.emit)
        view.setObjectName("Plain")
        heading.addWidget(view)
        main.addLayout(heading)
        self.delivery = label("", "ShortcutHint")
        self.delivery.hide()
        main.addWidget(self.delivery)
        timeline, rows = section()
        timeline.setObjectName("Timeline")
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        self.rows = []
        from PySide6.QtWidgets import QFrame

        self.dates = []
        self.actions = []
        for i in range(3):
            day = label("", "DateHeading")
            rows.addWidget(day)
            self.dates.append(day)
            line = QFrame()
            line.setObjectName("Rule")

            row = QWidget()
            cells = QHBoxLayout(row)
            cells.setContentsMargins(10, 12, 8, 12)
            cells.setSpacing(16)
            stamp = label("", "ShortcutHint")
            stamp.setFixedWidth(94)
            stamp.setStyleSheet("font-size:15px;border-right:1px solid #756f62")
            text = label("", "LatestText")
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            cells.addWidget(stamp)
            cells.addWidget(text, 1)
            copy = button("", lambda _, i=i: QApplication.clipboard().setText(self.values[i]))
            if i == 0:
                self.copy_button = copy
            copy.setAccessibleName("Copy dictation")
            copy.setIcon(action_icon("copy"))
            more = button("···", lambda _, i=i: self._open_entry(i))
            more.setAccessibleName("Open dictation in History")
            for b in [copy, more]:
                b.setObjectName("Plain")
                cells.addWidget(b)
            self.actions.append((copy, more))
            rows.addWidget(row)
            rows.addWidget(line)
            self.rows.append((row, line, stamp, text))
        self.recent_text = self.rows[0][-1]
        main.addWidget(timeline)
        main.addStretch()
        footer, bar = section()
        bar.setContentsMargins(10, 5, 10, 5)
        links = QHBoxLayout()
        link = button("   Your dictionary    │", self.dictionary_requested.emit)
        link.setIcon(navigation_icon("dictionary"))
        arrow = button("→", self.dictionary_requested.emit)
        for b in (link, arrow):
            b.setObjectName("Plain")
        links.addWidget(link)
        links.addWidget(self.words, 1)
        links.addWidget(arrow)
        bar.addLayout(links)
        layout.addWidget(footer)
        scroll.setWidget(content)
        root.addWidget(scroll)
        self.refresh_config()
        self.refresh_history()

    def _open_entry(self, i):
        self.history_requested.emit()
        self.window().history_page.select_entry(self.entry_ids[i])

    def _toggle_practice(self, visible):
        self._practice_chosen = True
        self.practice_area.setVisible(visible)
        self.practice_toggle.setText("Hide practice" if visible else "Try it here")

    def refresh_config(self):
        hotkey = self._config.get("hotkey", "f9") if self._config else "f9"
        from ui.pages._settings_sections import _hotkey_display_name

        key = _hotkey_display_name(str(hotkey))
        self.keycap.setText(key)
        hold = self._config and self._config.get("hotkey_mode", "toggle") == "hold"
        if hotkey == "mouse_middle":
            self.shortcut_label.setText(
                "Hold the wheel to dictate" if hold else "Middle-click to\ndictate"
            )
            self.mode_label.setText(
                "Speak, then release to paste" if hold else "Click again to paste into your app."
            )
            return
        self.shortcut_label.setText(f"{'Hold' if hold else 'Press'} {key} to dictate")
        self.mode_label.setText(
            "Speak, then release to paste" if hold else "Speak, then press again to paste"
        )

    def refresh_words(self):
        dictionary = getattr(self.window(), "personal_dict", None)
        terms = dictionary.recognition_terms() if dictionary else []
        self.words.setText(
            " · ".join(terms[:3]) or "Add names you use often or review spellings Rota has learned."
        )

    def _activate(self):
        self._practice_chosen = True
        if not self._recording:
            self.practice_field.setFocus()
        (self.stop_requested if self._recording else self.start_requested).emit()

    def on_audio_level(self, level):
        if (
            self._recording
            and self.isVisible()
            and not (self._config and self._config.get("reduced_motion", False))
        ):
            self.waveform.push(level)

    def update_status(self, text, color, compact_style=""):
        self._recording = "Recording" in text or "Listening" in text
        self.waveform.setVisible(
            self._recording and not (self._config and self._config.get("reduced_motion", False))
        )
        if not self._recording:
            self.waveform.clear()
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

    def show_delivery(self, text, message):
        if text and text == self._latest:
            self.delivery.setText(message)
            self.delivery.show()

    def refresh_history(self, highlight_latest=False):
        self.delivery.hide()
        entries = self.history_manager.get_entries() if self.history_manager else []
        self._latest = (entries[0][3] or entries[0][2] or "") if entries else ""
        self.refresh_words()
        self.values = [e[3] or e[2] or "" for e in entries[:3]]
        self.entry_ids = [e[0] for e in entries[:3]]
        previous = None
        for i, (row, line, stamp, text) in enumerate(self.rows):
            row.setVisible(i == 0 or i < len(entries))
            line.setVisible(i < len(entries))
            self.dates[i].hide()
            for b in self.actions[i]:
                b.setVisible(i < len(entries))
            if i >= len(entries):
                stamp.clear()
                text.setText("Your first dictation will appear here.")
                stamp.hide()
                continue
            stamp.show()
            try:
                date = datetime.fromisoformat(str(entries[i][1]))
                date = date.replace(tzinfo=date.tzinfo or UTC).astimezone()
                stamp.setText(date.strftime("%I:%M %p").lstrip("0"))
                if previous != date.date():
                    previous = date.date()
                    self.dates[i].setText(
                        ("Today, " if previous == datetime.now().date() else "")
                        + date.strftime("%b %d")
                    )
                    self.dates[i].show()
            except ValueError:
                stamp.clear()
            value = entries[i][3] or entries[i][2] or ""
            text.setText(value[:320] + ("…" if len(value) > 320 else ""))
        if not self._practice_chosen:
            self.practice_toggle.blockSignals(True)
            self.practice_toggle.setChecked(not entries)
            self.practice_toggle.blockSignals(False)
            self.practice_area.setVisible(not entries)
            self.practice_toggle.setText("Hide practice" if not entries else "Try it here")

    def update_stats(self, wpm, words_today, lifetime_words):
        # Detailed usage stays on the Insights page.
        self.refresh_words()

    def set_history_font(self, font):
        for _, _, _, text in self.rows:
            text.setFont(font)
