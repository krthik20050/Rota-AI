"""Searchable, recoverable dictations; formatting runs away from the GUI thread."""

from datetime import UTC, datetime, timedelta

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.components.hub import button, label
from ui.components.landscape import Landscape
from ui.components.recovery_panel import RecoveryPanel
from ui.pages.insights_page import comparison_markup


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
        root.setContentsMargins(16, 14, 16, 20)
        root.setSpacing(12)
        self.banner = Landscape("History")
        root.addWidget(self.banner)
        self.search = QLineEdit(self)
        self.search.hide()
        self.search.textChanged.connect(self.refresh)
        self.recovery_panel = RecoveryPanel()
        self.recovery_toggle = button("Saved recordings")
        self.recovery_toggle.setCheckable(True)
        self.recovery_toggle.hide()
        self.recovery_toggle.toggled.connect(self.recovery_panel.setVisible)
        root.addWidget(self.recovery_toggle)
        self.recovery_toggle.toggled.connect(self.banner.setHidden)
        root.addWidget(self.recovery_panel)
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
        split = QHBoxLayout()
        root.addLayout(split, 1)
        self.scroll.setFixedWidth(252)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        split.addWidget(self.scroll)
        self.detail = QScrollArea()
        self.detail.setWidgetResizable(True)
        panel = QWidget()
        panel.setObjectName("PageContent")
        self.detail.setWidget(panel)
        split.addWidget(self.detail, 1)
        body = QVBoxLayout(panel)
        body.setContentsMargins(14, 0, 6, 8)
        body.setSpacing(14)
        title = QHBoxLayout()
        self.stamp = label("", "GuideTitle")
        title.addWidget(self.stamp, 1)
        options = button("···")
        menu = QMenu(options)
        for caption, callback in [
            ("Format again", self._retry),
            ("Restore original", self._undo),
            ("Delete dictation", self._delete),
        ]:
            menu.addAction(caption, lambda checked=False, f=callback: f(self.selected))
        options.setMenu(menu)
        title.addWidget(options)
        body.addLayout(title)
        self.original = label("")
        self.final = label("")
        for name, field in [("Original", self.original), ("Final text", self.final)]:
            body.addWidget(label(name, "DateHeading"))
            field.setTextFormat(Qt.TextFormat.RichText)
            field.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            body.addWidget(field)
        actions = QHBoxLayout()
        actions.addWidget(
            button("Copy text", lambda: QApplication.clipboard().setText(self.value), True)
        )
        actions.addWidget(button("Add to dictionary", self._add_word))
        actions.addStretch()
        body.addLayout(actions)
        body.addStretch()
        self.selected = None
        self.group = QButtonGroup(self)
        self.refresh()

    def set_recoveries(self, entries, busy=False):
        self.recovery_toggle.setVisible(bool(entries))
        if not entries:
            self.recovery_toggle.setChecked(False)
        self.recovery_panel.set_entries(
            entries, busy=busy, expanded=self.recovery_toggle.isChecked()
        )

    def refresh(self, *_):
        rows = self.history_manager.get_entries(self.search.text())
        days = int(self.config.get("history_days", 2)) if self.config else 0
        date_display = self.config.get("date_display", "relative") if self.config else "relative"
        has_entries = bool(rows)
        if days:
            cutoff = datetime.now().astimezone().date() - timedelta(days=days - 1)

            def shown(row):
                try:
                    stamp = datetime.fromisoformat(str(row[1]))
                    return stamp.replace(tzinfo=stamp.tzinfo or UTC).astimezone().date() >= cutoff
                except ValueError:
                    return True

            rows = [row for row in rows if shown(row)]
        signature = (self.search.text(), date_display, days, has_entries, tuple(rows))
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
                    else "No dictations in this date range"
                    if has_entries
                    else "No dictations yet",
                    "EmptyTitle",
                )
            )
            self.items.addWidget(
                label(
                    "Try a different search."
                    if self.search.text()
                    else "Change the history range in Settings to see older dictations"
                    if has_entries
                    else "Your next saved dictation will appear here"
                )
            )
        self.detail.setVisible(bool(rows))
        self.entries = {}
        previous = None
        for entry in rows:
            try:
                dt = datetime.fromisoformat(str(entry[1]))
                dt = dt.replace(tzinfo=dt.tzinfo or UTC).astimezone()
                date = dt.strftime("%b %d, %Y")
                if date_display == "relative" and dt.date() == datetime.now().date():
                    date = "Today"
                time = dt.strftime("%I:%M %p").lstrip("0")
            except ValueError:
                date, time = "History", str(entry[1])
            if previous != date:
                self.items.addWidget(label(date, "SectionHeading"))
                previous = date
            value = entry[3] or entry[2] or ""
            preview = " ".join(value.split()).replace("&", "&&")
            btn = button(
                time
                + "   │   "
                + preview[:14]
                + ("\n" + preview[14:38] + "…" if len(preview) > 14 else "")
            )
            btn.setObjectName("Entry")
            btn.setCheckable(True)
            self.group.addButton(btn)
            btn.clicked.connect(lambda _, key=entry[0]: self.select_entry(key))
            self.items.addWidget(btn)
            self.entries[entry[0]] = (btn, time, entry[2] or "", value)
        self.items.addStretch()
        if rows:
            self.select_entry(self.selected if self.selected in self.entries else rows[0][0])

    def select_entry(self, key):
        if key not in self.entries:
            return
        self.selected = key
        btn, time, raw, self.value = self.entries[key]
        btn.setChecked(True)
        self.stamp.setText(time)
        from html import escape

        if max(len(raw), len(self.value)) <= 220:
            left, right = comparison_markup(raw, self.value)
        else:
            left, right = [escape(v).replace("\n", "<br>") for v in (raw, self.value)]
        self.original.setText(left)
        self.final.setText(right)
        self.detail.verticalScrollBar().setValue(0)

    def _add_word(self):
        word = self.final.selectedText() or self.original.selectedText()
        hub = self.window()
        hub._select_page("dictionary")
        hub.dictionary_page.open_add(word)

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
        self.original.setFont(font)
        self.final.setFont(font)
