"""
System tray icon for Rota AI.
Wispr Flow design: warm dark context menu, no emojis (per UI/UX Pro Max rules),
clean text labels, state-aware tooltip.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ui.styles.main_window_qss import ROTA_QSS


class RotaTrayIcon(QSystemTrayIcon):
    """System tray icon with Wispr-styled dark context menu."""

    def __init__(self, icon_path=None, parent=None):
        icon = QIcon(icon_path) if icon_path else QIcon.fromTheme("audio-input-microphone")
        super().__init__(icon, parent)
        self.setToolTip("Rota: Ready")
        self._init_menu()

    def _init_menu(self):
        self.menu = QMenu()
        self.menu.setWindowFlags(
            self.menu.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        # Wispr warm dark menu — #161618 base, soft corners, generous padding
        self.menu.setStyleSheet(ROTA_QSS)

        # Clean text labels — no emojis per UI/UX Pro Max rule
        self.open_action = QAction("Open Rota")
        self.menu.addAction(self.open_action)
        self.dictate_action = self.menu.addAction("Start dictation")
        self.history_action = self.menu.addAction("History")
        self.copy_latest_action = self.menu.addAction("Copy last dictation")

        self.settings_action = QAction("Settings")
        self.menu.addAction(self.settings_action)

        self.menu.addSeparator()

        self.mode_action = QAction("Mode: Hold to Record")
        self.menu.addAction(self.mode_action)

        self.ai_action = QAction("Smart Formatting: ON")
        self.ai_action.setCheckable(True)
        self.ai_action.setChecked(True)
        self.menu.addAction(self.ai_action)

        self.menu.addSeparator()

        self.report_action = QAction("Report a Bug")
        self.menu.addAction(self.report_action)

        self.exit_action = QAction("Quit Rota")
        self.menu.addAction(self.exit_action)

        self.setContextMenu(self.menu)

    def update_status(self, mode, ai_enabled):
        mode_text = "Push to talk" if mode == "hold" else "Hands free"
        self.mode_action.setText(f"Mode: {mode_text}")
        self.ai_action.setChecked(ai_enabled)
        self.ai_action.setText(f"Smart Formatting: {'ON' if ai_enabled else 'OFF'}")

    def update_runtime_state(self, state):
        states = {
            "IDLE": "Ready",
            "LISTENING": "Recording...",
            "PROCESSING": "Processing...",
            "ERROR": "Error",
        }
        self.setToolTip(f"Rota: {states.get(state, state)}")
        self.dictate_action.setText(
            "Finish dictation" if state == "LISTENING" else "Start dictation"
        )
        self.dictate_action.setEnabled(state not in ("PROCESSING", "INJECTING"))
