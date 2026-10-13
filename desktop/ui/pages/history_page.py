"""Searchable, recoverable dictations; formatting runs away from the GUI thread."""

from datetime import UTC, datetime, timedelta

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QMessageBox, QScrollArea, QVBoxLayout, QWidget

from ui.components.history_item import HistoryItemWidget
from ui.components.hub import button, label


class _ReformatThread(QThread):
    result = Signal(int, str)
    failure = Signal(str)

    def __init__(self, processor, entry_id, text, parent=None):
        super().__init__(parent)
        self.processor, self.entry_id, self.text = processor, entry_id, text

    def run(self):
        try:
            self.result.emit(self.entry_id, self.processor.process_text(self.text))
        except Exception:
            self.failure.emit("Couldn't format that. Your original text is still saved.")


class HistoryPage(QWidget):
    changed = Signal()

    def __init__(self, history_manager, ai_processor=None, config=None, parent=None):
        super().__init__(parent)
        self.history_manager, self.ai_processor, self.config = history_manager, ai_processor, config
        self._worker = None
        self._signature = None
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 32)
        root.setSpacing(16)
        root.addWidget(label("History", "PageTitle"))
        root.addWidget(label("Your words are here when you need them. Stored on this device."))
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search your dictations")
        self.search.setAccessibleName("Search dictation history")
        self.search.textChanged.connect(self.refresh)
        row.addWidget(self.search, 1)
        row.addWidget(button("Refresh", self.refresh))
        root.addLayout(row)
        self.notice = label("")
        self.notice.hide()
        root.addWidget(self.notice)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.content.setObjectName("HistoryContent")
        self.items = QVBoxLayout(self.content)
        self.items.setContentsMargins(0, 0, 12, 0)
        self.items.setSpacing(12)
        self.scroll.setWidget(self.content)
        root.addWidget(self.scroll, 1)
        self.refresh()

    def refresh(self, *_):
        rows = self.history_manager.get_entries(self.search.text())
        days = int(self.config.get("history_days", 2)) if self.config else 0
        date_display = self.config.get("date_display", "relative") if self.config else "relative"
        if days:
            cutoff = datetime.now().astimezone().date() - timedelta(days=days - 1)

            def shown(row):
                try:
                    stamp = datetime.fromisoformat(str(row[1]))
                    return stamp.replace(tzinfo=stamp.tzinfo or UTC).astimezone().date() >= cutoff
                except ValueError:
                    return True

            rows = [row for row in rows if shown(row)]
        signature = (self.search.text(), date_display, days, tuple(rows))
        if self._signature == signature:
            return
        self._signature = signature
        while self.items.count():
            item = self.items.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        if not rows:
            self.items.addSpacing(32)
            self.items.addWidget(
                label(
                    "No matching dictations"
                    if self.search.text()
                    else "Your words will be waiting here.",
                    "EmptyTitle",
                )
            )
            self.items.addWidget(
                label(
                    "Try a different search."
                    if self.search.text()
                    else "Use your shortcut in a text field. If insertion fails, recover your transcript here."
                )
            )
        for entry in rows:
            item = HistoryItemWidget(*entry, date_display=date_display)
            item.delete_requested.connect(self._delete)
            item.undo_requested.connect(self._undo)
            item.retry_requested.connect(self._retry)
            self.items.addWidget(item)
        self.items.addStretch()

    def _delete(self, entry_id):
        if (
            QMessageBox.question(
                self, "Delete dictation?", "This removes the saved transcript from this device."
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.history_manager.delete_entry(entry_id)
        self.refresh()
        self.changed.emit()

    def _undo(self, entry_id):
        row = self.history_manager.get_entry(entry_id)
        if row:
            self.history_manager.update_entry(entry_id, row[2])
            self.refresh()
            self.changed.emit()

    def _retry(self, entry_id):
        if self._worker and self._worker.isRunning():
            return
        row = self.history_manager.get_entry(entry_id)
        if not row:
            return
        if not self.ai_processor:
            self._show_notice("Enable smart formatting in Settings to format this transcript.")
            return
        self._show_notice("Formatting… Your saved text stays available.")
        worker = _ReformatThread(self.ai_processor, entry_id, row[2], self)
        worker.result.connect(self._formatted)
        worker.failure.connect(self._show_notice)
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(self._worker_finished)
        self._worker = worker
        worker.start()

    def _worker_finished(self):
        self._worker = None

    def _formatted(self, entry_id, text):
        # A deletion while formatting must never recreate the entry.
        if self.history_manager.get_entry(entry_id):
            self.history_manager.update_entry(entry_id, text)
            self._show_notice("Formatted. The original transcript is still available.")
            self.refresh()
            self.changed.emit()

    def _show_notice(self, message):
        self.notice.setText(message)
        self.notice.show()

    def set_history_font(self, font):
        self.content.setFont(font)
