"""Regression checks for truthful Hub status, real setup and saved recovery."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from data.config import ConfigManager
from data.history import HistoryManager
from ui.main_window import MainWindow
from ui.onboarding import OnboardingDialog
from ui.pages.history_page import HistoryPage

_APP = None


@pytest.fixture
def local_data(tmp_path):
    global _APP
    _APP = QApplication.instance() or QApplication([])
    config = ConfigManager(str(tmp_path / "config.json"))
    config._handle_startup = lambda: None
    config.set("hotkey", "f9")
    history = HistoryManager(str(tmp_path / "history.db"))
    yield config, history
    for widget in _APP.topLevelWidgets():
        widget.hide()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    history._conn.close()


def test_model_ready_does_not_mask_missing_shortcut(local_data):
    config, history = local_data
    hub = MainWindow(history, lambda: None, lambda: None, config=config)
    hub.update_hotkey_status("Speech model ready. Shortcut unavailable - check Settings.")
    assert not hub._recording_ready
    assert hub._status_pill.text() == "Setup needed"
    hub.update_hotkey_status("F9 ready (pynput)")
    assert hub._recording_ready
    hub.update_hotkey_status("Loading speech model... F9 ready (pynput)")
    assert not hub._recording_ready


def test_history_date_range_and_search_are_reversible(local_data):
    config, history = local_data
    history.add_entry("recent", "Recent words", False)
    history.add_entry("old", "Older words", False)
    old_stamp = (datetime.now(UTC) - timedelta(days=9)).isoformat()
    history._conn.execute("UPDATE history SET timestamp=? WHERE raw_text='old'", (old_stamp,))
    history._conn.commit()
    page = HistoryPage(history, config=config)
    assert len(page._signature[-1]) == 1
    config.set("history_days", 0)
    page.refresh()
    assert len(page._signature[-1]) == 2
    config.set("date_display", "absolute")
    page.refresh()
    assert page._signature[1] == "absolute"
    page.search.setText("no-match")
    assert len(page._signature[-1]) == 0
    page.search.clear()
    assert len(page._signature[-1]) == 2
    assert len(history.get_entries()) == 2


def test_reopening_setup_does_not_erase_completion(local_data):
    config, _ = local_data
    config.set("onboarding_complete", True)
    setup = OnboardingDialog(config=config)
    setup.reject()
    assert config.get("onboarding_complete") is True


def test_setup_requires_real_microphone_and_pipeline_result(local_data):
    config, _ = local_data
    setup = OnboardingDialog(config=config)
    setup._show_step(setup._PRACTICE)
    setup._practice_input.setPlainText("Typed words are not evidence")
    assert not setup._practice_verified
    setup._practice_active = True
    setup.receive_practice_result("Real pipeline words")
    assert setup._practice_verified
    setup._audio_verified = True
    setup._show_step(setup._READY)
    setup._finish()
    assert config.get("onboarding_complete") is True


def test_failed_atomic_save_preserves_previous_config(local_data, monkeypatch):
    config, _ = local_data
    config.save()
    previous = open(config.config_path, encoding="utf-8").read()
    config.set("hotkey", "f8")
    monkeypatch.setattr("data.config.os.replace", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError):
        config.save()
    assert open(config.config_path, encoding="utf-8").read() == previous


def test_retained_hub_focus_does_not_redirect_external_dictation(monkeypatch):
    from types import SimpleNamespace

    from app.hotkey_mixin import HotkeyMixin
    from app.signal_bridges import RecordingState

    field = object()
    monkeypatch.setattr(QApplication, "focusWidget", lambda: field)
    dispatch = Mock()
    app = SimpleNamespace(
        state=RecordingState.IDLE,
        _recording_enabled=True,
        _dispatch_pipeline_action=dispatch,
        hotkey_handler=None,
        main_window=SimpleNamespace(
            isActiveWindow=lambda: False, home_page=SimpleNamespace(practice_field=field)
        ),
        _handle_manual_start=Mock(),
    )
    HotkeyMixin._handle_hotkey_start(app)
    dispatch.assert_called_once_with("start")
    app._handle_manual_start.assert_not_called()


@pytest.mark.parametrize("changed", [False, True])
def test_clipboard_restore_respects_later_user_copy(monkeypatch, changed):
    from injection.injector import TextInjector

    injector = TextInjector.__new__(TextInjector)
    injector._pending_clipboard_restore = "previous clipboard"
    injector._pending_injection_succeeded = True
    injector._pending_injected_text = "dictated words"
    injector._pending_clipboard_sequence = 41
    monkeypatch.setattr(injector, "_clipboard_sequence", lambda: 41)
    copy = Mock()
    monkeypatch.setattr(
        "injection.injector.pyperclip.paste", lambda: "user copied" if changed else "dictated words"
    )
    monkeypatch.setattr("injection.injector.pyperclip.copy", copy)
    injector.restore_clipboard()
    if changed:
        copy.assert_not_called()
    else:
        copy.assert_called_once_with("previous clipboard")
