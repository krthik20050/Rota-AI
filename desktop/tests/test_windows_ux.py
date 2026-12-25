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
    assert not page.live_feedback_check.isHidden()
    page.live_feedback_check.setChecked(False)
    page._save_config()
    assert config.get("live_transcription_enabled") is False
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


def test_history_compare_and_copy_active_version():
    from ui.components.history_item import HistoryItemWidget

    _app = QApplication.instance() or QApplication([])
    item = HistoryItemWidget(12, "today", "raw words", "Raw words.", False)
    item._copy = Mock()
    item.original_toggle.click()
    assert item.cleaned_label.text() == "raw words"
    item.copy_btn.click()
    item._copy.assert_called_once_with("raw words")
    item.original_toggle.click()
    assert item.cleaned_label.text() == "Raw words."
    item.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_explicit_name_correction_is_literal_and_does_not_chain(tmp_path):
    from data.snippets import SnippetsManager

    rules = SnippetsManager(str(tmp_path / "snippets.json"))
    rules.set("rotta", "Rota AI", "Corrections")
    rules.set("Rota AI", "Something else", "Corrections")
    rules.set("poll request", "pull request", "Corrections")
    assert rules.expand("Open a poll request for Rotta.") == "Open a pull request for Rota AI."
    assert rules.expand("Rotta") == "Rota AI"
    assert rules.expand("rottable") is None
    rules.disable("rotta")
    assert rules.expand("Try Rotta here.") is None
    rules.set("mirror", "Meera", "Corrections")
    rules.set("Meera", "Mira", "Corrections")
    assert rules.expand("Ask Mirror today.") == "Ask Meera today."


def test_dark_window_icons_and_actions():
    from PySide6.QtGui import QIcon

    from ui.components.hub import action_icon

    app = QApplication.instance() or QApplication([])
    images = []
    for key in ("WinBtn", "MaxBtn", "RestoreBtn", "CloseBtn"):
        icon = action_icon(key)
        assert isinstance(icon, QIcon)
        img = icon.pixmap(20, 20).toImage()
        pixels = [img.pixelColor(x, y) for x in range(img.width()) for y in range(img.height())]
        assert sum(c.alpha() > 180 and c.lightness() > 215 for c in pixels) >= 14
        assert img not in images
        images.append(img)
    assert app


def test_shortcut_and_delivery_follow_the_current_transcript():
    _app = QApplication.instance() or QApplication([])
    history = Mock()
    history.get_entries.return_value = [(1, "today", "raw", "Call Vivek.")]
    page = HomePage(history, None, {"hotkey": "alt_l", "hotkey_mode": "toggle"})
    assert "Left Alt" in page.shortcut_label.text()
    page.show_delivery("Call Vivek.", "Paste sent")
    assert not page.delivery.isHidden()
    history.get_entries.return_value = []
    page.refresh_history()
    assert page.delivery.isHidden()
    assert page.copy_button.isHidden()
    page.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_comparison_tracks_clear_and_list_formatting():
    from ui.pages.insights_page import InsightsPage

    _app = QApplication.instance() or QApplication([])
    history = Mock()
    history.get_entries.return_value = [
        (1, "today", "pack tea and coffee", "Pack:\n• Tea\n• Coffee")
    ]
    page = InsightsPage({}, history)
    assert "list" in page.observation.text()
    history.get_entries.return_value = []
    page.refresh_comparison()
    assert "Coffee" not in page.examples[1].text()
    page.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_comparison_marks_edits_and_escapes_literal_markup():
    from ui.pages.insights_page import comparison_markup

    raw, final = comparison_markup("send tea and milk", "Send tea, and milk.")
    assert ">send</span>" in raw
    assert ">Send</span>" in final
    assert ">,</span>" in final and ">.</span>" in final
    assert ">tea</span>" not in final
    same = "<img src='abc'> & tea"
    raw, final = comparison_markup(same, same)
    assert raw == final and "<img" not in raw and "&lt;img" in raw
    assert "<span" not in raw
    assert "<br>" in comparison_markup("tea milk", "• tea\n• milk")[1]
    assert comparison_markup("a" * 260, "b" * 260)[1].endswith("…")


def test_home_waveform_only_appears_while_listening():
    _app = QApplication.instance() or QApplication([])
    page = HomePage(None, None, {"hotkey": "alt_l"})
    assert page.keycap.text() == "Left Alt"
    assert page.waveform.isHidden()
    page.update_status("Listening · Esc to cancel", "")
    assert not page.waveform.isHidden()
    page.update_status("Processing", "")
    assert page.waveform.isHidden()
    page._config["reduced_motion"] = True
    page.update_status("Listening", "")
    assert page.waveform.isHidden()
    page.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_saved_recordings_are_only_shown_on_request_in_history():
    from ui.components.recovery_panel import RecoveryPanel
    from ui.pages.history_page import HistoryPage

    _app = QApplication.instance() or QApplication([])
    history = Mock()
    history.get_entries.return_value = []
    home = HomePage(history, None, {})
    page = HistoryPage(history)
    assert home.findChild(RecoveryPanel) is None
    entries = [{"id": "1", "created": "2026-12-17", "status": "partial", "text": "Draft"}]
    page.set_recoveries(entries)
    assert not page.recovery_toggle.isHidden()
    assert page.recovery_panel.isHidden()
    page.recovery_toggle.click()
    assert not page.recovery_panel.isHidden()
    assert page.recovery_panel.preview.toPlainText() == "Draft"
    page.set_recoveries([])
    assert page.recovery_toggle.isHidden()
    page.set_recoveries(entries)
    assert page.recovery_panel.isHidden()
    home.deleteLater()
    page.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
