"""Compatibility dialog using the same History page as the Hub."""

from PySide6.QtWidgets import QDialog, QVBoxLayout

from ui.pages.history_page import HistoryPage
from ui.styles.main_window_qss import ROTA_QSS


class HistoryWindow(QDialog):
    def __init__(self, history_manager, ai_processor=None, date_display="relative", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Rota History")
        self.resize(760, 640)
        self.setStyleSheet(ROTA_QSS)
        layout = QVBoxLayout(self)
        layout.addWidget(HistoryPage(history_manager, ai_processor, parent=self))
