"""Compatibility dialog using the same Settings page as the Hub."""

from PySide6.QtWidgets import QDialog, QVBoxLayout

from ui.pages.settings_page import SettingsPage
from ui.styles.main_window_qss import ROTA_QSS
from ui.widgets.combo_boxes import NonScrollComboBox, SmartComboBox

__all__ = ["SettingsWindow", "SmartComboBox", "NonScrollComboBox"]


class SettingsWindow(QDialog):
    def __init__(self, config_manager):
        super().__init__()
        self.setWindowTitle("Rota Settings")
        self.resize(860, 700)
        self.setStyleSheet(ROTA_QSS)
        layout = QVBoxLayout(self)
        self.page = SettingsPage(
            config_manager, on_save=self.accept, on_back=self.reject, parent=self
        )
        self.page._load_config()
        layout.addWidget(self.page)
