"""Recover incomplete dictation without changing focus in another application."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication, QComboBox, QHBoxLayout, QTextEdit, QVBoxLayout, QWidget

from ui.components.hub import button, label


class RecoveryPanel(QWidget):
    retry_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries = []
        self._busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label("Recover a dictation", "SectionHeading"))
        self.picker = QComboBox()
        self.picker.setAccessibleName("Saved recordings")
        self.picker.currentIndexChanged.connect(self._selected)
        layout.addWidget(self.picker)
        self.status = label("")
        layout.addWidget(self.status)
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName("Recovered words")
        self.preview.setFixedHeight(100)
        layout.addWidget(self.preview)
        actions = QHBoxLayout()
        self.retry = button("Retry remaining audio", self._retry, primary=True)
        self.copy = button("Copy recovered words", self._copy)
        self.delete = button("Delete recording", self._delete)
        for control in (self.retry, self.copy, self.delete):
            actions.addWidget(control)
        actions.addStretch()
        layout.addLayout(actions)
        layout.addWidget(
            label(
                "Recovery audio stays on this computer until you delete it. Retry uses your "
                "transcription service. Recovered words are shown here for you to copy.",
                "ShortcutHint",
            )
        )
        self.hide()

    def set_entries(self, entries, busy=False, *, expanded=True):
        selected = self.picker.currentData()
        self._entries = entries
        self._busy = busy
        self.picker.blockSignals(True)
        self.picker.clear()
        for entry in entries:
            state = "Ready to copy" if entry["status"] == "ready" else "Incomplete"
            self.picker.addItem(f"{entry['created']} UTC · {state}", entry["id"])
        index = self.picker.findData(selected)
        if index >= 0:
            self.picker.setCurrentIndex(index)
        self.picker.blockSignals(False)
        self.setVisible(bool(entries) and expanded)
        self._selected()

    def _selected(self):
        entry = next((e for e in self._entries if e["id"] == self.picker.currentData()), None)
        ready = entry is not None and entry["status"] == "ready"
        self.preview.setPlainText(entry["text"] if entry else "")
        self.status.setText(
            "Recovering…"
            if self._busy
            else (
                "Recovered. Review and copy your words."
                if ready
                else "This dictation is incomplete. Retry to recover the remaining words."
            )
        )
        self.retry.setEnabled(bool(entry) and not ready and not self._busy)
        self.delete.setEnabled(bool(entry) and not self._busy)
        self.copy.setEnabled(bool(entry and entry["text"]))
        self.copy.setText("Copy text" if ready else "Copy partial text")

    def _retry(self):
        self.retry_requested.emit(self.picker.currentData())

    def _delete(self):
        self.delete_requested.emit(self.picker.currentData())

    def _copy(self):
        QApplication.clipboard().setText(self.preview.toPlainText())
