from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

_DICT_PATH = Path(__file__).parent.parent.parent / "data" / "dictionary.json"


class DictionaryPage(QWidget):
    def __init__(self, personal_dict=None, parent=None):
        super().__init__(parent)
        self.personal_dict = personal_dict
        self._setup_ui()

    def _setup_ui(self):
        lay = QVBoxLayout(self)
        from PySide6.QtWidgets import QButtonGroup

        from ui.components.hub import button
        from ui.components.landscape import Landscape

        lay.setContentsMargins(16, 14, 16, 20)
        lay.setSpacing(12)
        lay.addWidget(Landscape("Dictionary", "Names and spellings Rota learns from you"))
        tabs = QHBoxLayout()
        self.filters = QButtonGroup(self)
        for title in ["All words", "Learned", "Added by you"]:
            b = button(title)
            b.setObjectName("Filter")
            b.setCheckable(True)
            self.filters.addButton(b)
            b.setChecked(title == "All words")
            tabs.addWidget(b)
        self.filters.buttonClicked.connect(self._dict_refresh)
        tabs.addStretch()
        tabs.addWidget(button("+  Add word", lambda: self.open_add(), True))
        lay.addLayout(tabs)
        self._dict_search_input = QLineEdit(self)
        self._dict_search_input.hide()
        self._dict_search_input.textChanged.connect(self._dict_refresh)
        self.entry = QWidget()
        bar = QHBoxLayout(self.entry)
        self._dict_input = QLineEdit()
        self._dict_input.setPlaceholderText("Word or phrase")
        self._dict_input.returnPressed.connect(self._dict_add_word)
        bar.addWidget(self._dict_input, 1)
        bar.addWidget(button("Add", self._dict_add_word, True))
        bar.addWidget(button("Cancel", self.entry.hide))
        lay.addWidget(self.entry)
        self.entry.hide()
        lay.addWidget(self._table_row(["Word", "Source", "Last used"]))

        # Phonetic correction suggestion panel
        self._suggestion_panel = QFrame()
        self._suggestion_panel.setObjectName("PhoneticSuggestionPanel")
        self._suggestion_panel.setVisible(False)
        suggestion_lay = QHBoxLayout(self._suggestion_panel)
        suggestion_lay.setContentsMargins(12, 8, 12, 8)
        suggestion_lay.setSpacing(8)
        self._suggestion_icon = QLabel("💡")
        self._suggestion_icon.setFixedWidth(24)
        suggestion_lay.addWidget(self._suggestion_icon)
        self._suggestion_text = QLabel("")
        self._suggestion_text.setWordWrap(True)
        suggestion_lay.addWidget(self._suggestion_text, 1)
        self._suggestion_add_btn = QPushButton("Add to Dictionary")
        self._suggestion_add_btn.setObjectName("SuggestionAddBtn")
        self._suggestion_add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._suggestion_add_btn.setVisible(False)
        suggestion_lay.addWidget(self._suggestion_add_btn)
        self._suggestion_dismiss_btn = QPushButton("Remove")
        self._suggestion_dismiss_btn.setMinimumSize(30, 30)
        self._suggestion_dismiss_btn.setAccessibleName("Dismiss spelling suggestion")
        self._suggestion_dismiss_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._suggestion_dismiss_btn.clicked.connect(
            lambda: self._suggestion_panel.setVisible(False)
        )
        suggestion_lay.addWidget(self._suggestion_dismiss_btn)
        lay.addWidget(self._suggestion_panel)

        self._dict_scroll = QScrollArea()
        self._dict_scroll.setWidgetResizable(True)
        self._dict_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._dict_scroll.setObjectName("HistoryScroll")
        self._dict_container = QWidget()
        self._dict_container.setObjectName("DictContainer")
        self._dict_container.setStyleSheet("background: transparent;")
        self._dict_container.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._dict_layout = QVBoxLayout(self._dict_container)
        self._dict_layout.setContentsMargins(0, 0, 0, 0)
        self._dict_layout.setSpacing(8)
        self._dict_scroll.setWidget(self._dict_container)
        lay.addWidget(self._dict_scroll, 1)

        self._dict_refresh()

    def _dict_load(self) -> dict:
        if self.personal_dict is not None:
            return {"vocabulary": self.personal_dict.get_terms()}
        try:
            with open(_DICT_PATH, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"vocabulary": [], "initial_prompt": ""}

    def _dict_save(self, data: dict) -> None:
        if self.personal_dict is not None:
            return
        try:
            words = data.get("vocabulary", [])
            if words:
                data["initial_prompt"] = (
                    "This is a dictation app. Key terms: " + ", ".join(words) + "."
                )
            else:
                data["initial_prompt"] = ""
            with open(_DICT_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def open_add(self, word=""):
        self.entry.show()
        self._dict_input.setText(word)
        self._dict_input.setFocus()

    def _table_row(self, values, word=None):
        from PySide6.QtWidgets import QMenu

        from ui.components.hub import button, label

        frame = QFrame()
        frame.setObjectName("Ledger")
        bar = QHBoxLayout(frame)
        bar.setContentsMargins(8, 4, 8, 5)
        for text, weight in zip(values, [3, 4, 3], strict=True):
            bar.addWidget(label(text, "Subtitle" if word else "DateHeading"), weight)
        if word:
            more = button("···")
            more.setAccessibleName("Actions for " + word)
            more.setObjectName("Plain")
            menu = QMenu(more)
            menu.addAction("Remove word", lambda: self._dict_remove_word(word))
            more.setMenu(menu)
            more.setFixedWidth(52)
            bar.addWidget(more)
        else:
            bar.addSpacing(58)
        return frame

    def _dict_refresh(self, *_):
        from ui.components.hub import label

        while self._dict_layout.count():
            w = self._dict_layout.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        query = self._dict_search_input.text().lower().strip()
        source = self.filters.checkedButton().text()
        details = getattr(self.personal_dict, "details", {})
        for word in self._dict_load().get("vocabulary", []):
            info = details.get(word, {})
            kind = info.get("source", "Existing word")
            if (source == "All words" or source == kind) and query in word.lower():
                self._dict_layout.addWidget(
                    self._table_row([word, kind, info.get("last", "—")], word)
                )
        if not self._dict_layout.count():
            self._dict_layout.addWidget(
                label(
                    "No matching words"
                    if query or source != "All words"
                    else "Add a name or spelling to get started."
                )
            )
        self._dict_layout.addStretch()

    def _dict_add_word(self):
        word = self._dict_input.text().strip()
        if not word:
            return
        if self.personal_dict is not None:
            self.personal_dict.add_term(word)
        else:
            data = self._dict_load()
            vocab = data.get("vocabulary", [])
            if word not in vocab:
                vocab.append(word)
                data["vocabulary"] = vocab
                self._dict_save(data)
        self.entry.hide()
        self.filters.buttons()[0].setChecked(True)
        self._dict_input.clear()
        self._dict_refresh()

    def _dict_remove_word(self, word: str):
        if self.personal_dict is not None:
            self.personal_dict.remove_term(word)
        else:
            data = self._dict_load()
            vocab = data.get("vocabulary", [])
            if word in vocab:
                vocab.remove(word)
                data["vocabulary"] = vocab
                self._dict_save(data)
        self._dict_refresh()

    def refresh(self):
        self._dict_refresh()

    def show_phonetic_suggestion(self, spoken: str, suggested: str):
        """Show a suggestion to add a word to the dictionary after Whisper mishears it."""
        self._suggestion_text.setText(
            f"Did you mean <b>{suggested}</b>? Rota heard "
            f"\"{spoken}\" — adding '{suggested}' to the dictionary improves accuracy."
        )
        self._suggestion_add_btn.setVisible(True)
        self._suggestion_add_btn.clicked.disconnect()
        self._suggestion_add_btn.clicked.connect(lambda: self._add_suggestion_word(suggested))
        self._suggestion_panel.setVisible(True)

    def _add_suggestion_word(self, word: str):
        """Add a suggested word to the dictionary."""
        if self.personal_dict is not None:
            self.personal_dict.add_term(word)
        else:
            data = self._dict_load()
            vocab = data.get("vocabulary", [])
            if word not in vocab:
                vocab.append(word)
                data["vocabulary"] = vocab
                self._dict_save(data)
        self._suggestion_text.setText(f'✅ Added <b>"{word}"</b> to dictionary!')
        self._suggestion_add_btn.setVisible(False)
        self._dict_refresh()
