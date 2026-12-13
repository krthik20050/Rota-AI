"""Daily-use disclosure must preserve practice and advanced settings values."""

from unittest.mock import Mock

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from data.config import ConfigManager
from ui.pages.home_page import HomePage
from ui.pages.settings_page import SettingsPage


def test_returning_user_can_reopen_practice_and_keep_it_after_dictation(tmp_path):
    _app = QApplication.instance() or QApplication([])
    history = Mock()
    history.get_entries.return_value = [(1, "today", "raw", "Last sentence")]
    page = HomePage(history, None, {})
    assert page.practice_area.isHidden()
    page.practice_toggle.click()
    assert not page.practice_area.isHidden()
    started = Mock()
    page.start_requested.connect(started)
    page.start_button.click()
    started.assert_called_once()
    page.refresh_history()
    assert not page.practice_area.isHidden()
    assert page.start_button.text() == "Try dictation here"
    page.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_first_sentence_practice_is_visible():
    _app = QApplication.instance() or QApplication([])
    history = Mock()
    history.get_entries.return_value = []
    page = HomePage(history, None, {})
    assert not page.practice_area.isHidden()
    assert page.practice_toggle.isChecked()
    page.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_collapsed_advanced_settings_round_trip(tmp_path):
    _app = QApplication.instance() or QApplication([])
    config = ConfigManager(str(tmp_path / "config.json"))
    config._handle_startup = lambda: None
    config.set("model_size", "medium")
    config.set("transcription_quality", "high")
    config.set("cpu_threads", 4)
    page = SettingsPage(config)
    page._load_config()
    assert page.advanced_recording_panel.isHidden()
    assert page.live_feedback_check.isHidden()
    page._save_config()
    assert config.get("model_size") == "medium"
    assert config.get("transcription_quality") == "high"
    assert config.get("cpu_threads") == 4
    page.advanced_recording_button.click()
    assert not page.advanced_recording_panel.isHidden()
    page.model_size_combo.setCurrentIndex(page.model_size_combo.findData("small"))
    page.advanced_recording_button.click()
    page._save_config()
    assert config.get("model_size") == "small"
    page.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_first_run_uses_bundled_model(tmp_path):
    fresh = ConfigManager(str(tmp_path / "clean.json"))
    assert fresh.get("model_size") == "base.en"


def test_windows_taskbar_properties_are_set_before_app_id(monkeypatch):
    import sys

    import pytest

    if sys.platform != "win32":
        pytest.skip("Windows shell only")
    from win32com.propsys import propsys, pscon

    from injection.windows_input import set_taskbar_identity

    store = Mock()
    monkeypatch.setattr(propsys, "SHGetPropertyStoreForWindow", lambda *_: store)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    set_taskbar_identity(42, "ignored.ico")
    calls = [(c.args[0], c.args[1].GetValue()) for c in store.SetValue.call_args_list]
    assert (pscon.PKEY_AppUserModel_RelaunchIconResource, sys.executable + ",0") in calls
    assert calls[-1] == (pscon.PKEY_AppUserModel_ID, "RotaAI.Desktop")
