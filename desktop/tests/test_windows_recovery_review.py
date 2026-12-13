"""Independent recovery and large-font Bar regressions; no real clipboard writes."""

from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QFontDatabase, QFontMetrics
from PySide6.QtWidgets import QApplication

from app.rota_app import RotaApp
from ui.overlay.pill_overlay import PillOverlay
from ui.overlay.pill_state import PillOutcome


def test_copy_recovery_uses_expansion_without_internal_cursor_marker(monkeypatch):
    clipboard = Mock()
    monkeypatch.setattr("app.rota_app.QApplication", SimpleNamespace(clipboard=lambda: clipboard))
    app = SimpleNamespace(
        _latest_delivery_text="Hello __CURSOR_MARKER__Kind regards.",
        _latest_cleaned_text="my signature",
        _latest_raw_text="my signature",
        snippets=SimpleNamespace(cursor_marker=lambda: "__CURSOR_MARKER__"),
        injector=SimpleNamespace(clipboard_restore_token=12),
        show_toast=Mock(),
        history=Mock(),
    )
    RotaApp._copy_last_dictation(app)
    clipboard.setText.assert_called_once_with("Hello Kind regards.")
    assert app.injector.clipboard_restore_token == 13
    app.history.get_entries.assert_not_called()


def test_no_speech_bar_fits_largest_supported_font(monkeypatch):
    app = QApplication.instance() or QApplication([])
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
    monkeypatch.setattr("ui.overlay.pill_overlay.play_haptic", lambda *_: None)
    bar = PillOverlay()
    bar.set_reduced_motion(True)
    bar.set_text_font("Segoe UI", 18)
    bar.show_outcome(PillOutcome.NO_SPEECH)
    app.processEvents()
    text_width = QFontMetrics(bar._font).horizontalAdvance(bar._outcome_text)
    assert bar.width() >= text_width + 24
    bar.hide()
    bar.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
