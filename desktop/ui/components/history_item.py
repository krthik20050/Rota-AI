"""A native transcript row with selectable text and useful recovery actions."""

from datetime import UTC, datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QMenu,
    QTextEdit,
    QVBoxLayout,
)

from ui.components.hub import button, label
from ui.styles.main_window_qss import ROTA_QSS


class _TranscriptDialog(QDialog):
    def __init__(self, raw_text, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Original transcript")
        self.resize(560, 360)
        self.setStyleSheet(ROTA_QSS)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(label("Original transcript", "SectionHeading"))
        body = QTextEdit()
        body.setAccessibleName("Original dictation text")
        body.setPlainText(raw_text or "No original transcript was saved.")
        body.setReadOnly(True)
        layout.addWidget(body)
        layout.addWidget(button("Close", self.accept))


class HistoryItemWidget(QFrame):
    copy_requested = Signal(str)
    copy_raw_requested = Signal(str)
    delete_requested = Signal(int)
    retry_requested = Signal(int)
    transcript_requested = Signal(int)
    undo_requested = Signal(int)
    extract_audio_requested = Signal(int)  # Compatibility with older callers.

    def __init__(
        self,
        entry_id,
        timestamp,
        raw_text,
        cleaned_text,
        is_prompt,
        is_latest=False,
        parent=None,
        date_display="relative",
    ):
        super().__init__(parent)
        self.entry_id = entry_id
        self.raw_text_value = raw_text or ""
        self.cleaned_text_value = cleaned_text or raw_text or ""
        self.setObjectName("TranscriptRow")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        metadata = QHBoxLayout()
        try:
            stamp = datetime.fromisoformat(str(timestamp)).replace(tzinfo=UTC).astimezone()
            day_delta = (datetime.now().astimezone().date() - stamp.date()).days
            prefix = (
                "Today"
                if day_delta == 0
                else "Yesterday"
                if day_delta == 1
                else stamp.strftime("%d %b %Y")
            )
            display = (
                stamp.strftime("%Y-%m-%d · %H:%M")
                if date_display == "absolute"
                else f"{prefix} · {stamp:%H:%M}"
            )
        except ValueError:
            display = str(timestamp)
        metadata.addWidget(label(display, "ShortcutHint"))
        metadata.addStretch()
        if is_prompt:
            metadata.addWidget(label("Action", "PromptBadge"))
        self.original_toggle = button("Original")
        self.original_toggle.setObjectName("CompareOriginal")
        self.original_toggle.setAccessibleName("Show original transcript")
        self.original_toggle.setCheckable(True)
        self.original_toggle.setVisible(
            bool(self.raw_text_value and self.raw_text_value != self.cleaned_text_value)
        )
        self.original_toggle.toggled.connect(self._compare)
        metadata.addWidget(self.original_toggle)
        self.copy_btn = button("Copy", self._emit_copy)
        self.copy_btn.setAccessibleName("Copy dictation")
        metadata.addWidget(self.copy_btn)
        self.menu_btn = button("More", self._show_menu)
        self.menu_btn.setAccessibleName("More dictation actions")
        metadata.addWidget(self.menu_btn)
        layout.addLayout(metadata)
        self.cleaned_label = label(self.cleaned_text_value, "TranscriptText")
        self.cleaned_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.cleaned_label.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout.addWidget(self.cleaned_label)

    def _copy(self, text):
        QApplication.clipboard().setText(text)
        self.copy_btn.setText("Copied")
        QTimer.singleShot(1200, self, lambda: self.copy_btn.setText("Copy"))

    def _compare(self, original):
        self.cleaned_label.setText(self.raw_text_value if original else self.cleaned_text_value)

    def _emit_copy(self):
        self._copy(self.cleaned_label.text())
        self.copy_requested.emit(self.cleaned_label.text())

    def _show_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet(ROTA_QSS)
        menu.addAction("View original transcript", self._show_transcript)
        menu.addAction("Copy original", lambda: self._copy(self.raw_text_value))
        menu.addAction("Format again", lambda: self.retry_requested.emit(self.entry_id))
        menu.addAction("Restore original text", lambda: self.undo_requested.emit(self.entry_id))
        menu.addSeparator()
        menu.addAction("Delete", lambda: self.delete_requested.emit(self.entry_id))
        menu.exec(self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft()))

    def _show_transcript(self):
        _TranscriptDialog(self.raw_text_value, self).exec()

    def update_cleaned_text(self, new_text):
        self.cleaned_text_value = new_text or ""
        self.original_toggle.setChecked(False)
        self.original_toggle.setVisible(
            bool(self.raw_text_value and self.raw_text_value != self.cleaned_text_value)
        )
        self.cleaned_label.setText(self.cleaned_text_value)
