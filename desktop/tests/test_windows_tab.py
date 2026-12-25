"""Windows hook routing for Tab dictation and ordinary keyboard shortcuts."""

import ctypes
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from audio.hotkey import HotkeyHandler


def test_tab_consumed_once_per_press_and_modified_tab_passes_through(monkeypatch):
    start, stop = Mock(), Mock()
    handler = HotkeyHandler(hotkey="tab", start_callback=start, stop_callback=stop)
    handler._listener = Mock()
    tab = SimpleNamespace(vkCode=9)
    pressed = set()
    user32 = SimpleNamespace(GetAsyncKeyState=lambda key: 0x8000 if key in pressed else 0)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)

    for modifier in (0x10, 0x11, 0x12, 0x5B, 0x5C):
        pressed.add(modifier)
        assert handler._filter_windows_tab(0x100, tab) is False
        pressed.clear()
        assert handler._filter_windows_tab(0x101, tab) is False
    start.assert_not_called()
    handler._listener.suppress_event.assert_not_called()

    for _ in range(2):
        handler._filter_windows_tab(0x100, tab)
        handler._filter_windows_tab(0x100, tab)
        handler._filter_windows_tab(0x101, tab)
    start.assert_called_once_with()
    stop.assert_called_once_with()
    assert handler._listener.suppress_event.call_count == 6


@pytest.mark.parametrize("hotkey", ["f9", "ctrl+tab"])
def test_other_shortcuts_keep_normal_key_dispatch(hotkey):
    handler = HotkeyHandler(hotkey=hotkey)
    assert handler._filter_windows_tab(0x100, SimpleNamespace(vkCode=9)) is True


def test_injected_keyboard_events_pass_to_windows_without_dictation():
    handler = HotkeyHandler(hotkey="ctrl_l")
    for vk in (162, 86):
        for msg in (0x100, 0x101):
            assert handler._filter_windows_tab(msg, SimpleNamespace(vkCode=vk, flags=0x10)) is False


@pytest.mark.parametrize("shortcut", ["ctrl_l", "ctrl+alt"])
def test_only_clean_modifier_taps_toggle(shortcut):
    from audio.hotkey import pynput_keyboard as kb

    if kb is None:
        pytest.skip("pynput unavailable")
    start, stop = Mock(), Mock()
    h = HotkeyHandler(hotkey=shortcut, start_callback=start, stop_callback=stop)
    down, up = h._on_pynput_press, h._on_pynput_release
    ctrl, alt = kb.Key.ctrl_l, kb.Key.alt_l
    for other in [kb.KeyCode.from_char("v"), kb.KeyCode.from_char("c"), alt]:
        down(ctrl)
        down(other)
        if other == alt:
            down(kb.Key.space)
            up(kb.Key.space)
        up(other)
        up(ctrl)
    start.assert_not_called()

    def tap():
        down(ctrl)
        if shortcut == "ctrl+alt":
            down(alt)
            up(alt)
        up(ctrl)

    tap()
    start.assert_called_once()
    down(ctrl)
    down(kb.KeyCode.from_char("v"))
    up(kb.KeyCode.from_char("v"))
    up(ctrl)
    stop.assert_not_called()
    tap()
    stop.assert_called_once()


def test_success_can_start_another_session_before_the_animation_finishes(monkeypatch):
    from app.hotkey_mixin import HotkeyMixin
    from app.recording_state_mixin import RecordingStateMixin
    from app.signal_bridges import RecordingState

    runner = Mock()
    app = SimpleNamespace(
        state=RecordingState.SUCCESS,
        _recording_enabled=True,
        main_window=Mock(),
        _dispatch_pipeline_action=runner,
    )
    app.main_window.isActiveWindow.return_value = False
    app._set_state = lambda state, reason: setattr(app, "state", state)
    monkeypatch.setattr("app.hotkey_mixin.QApplication", SimpleNamespace(focusWidget=lambda: None))
    HotkeyMixin._handle_hotkey_start(app)
    runner.assert_called_once_with("start")
    app.state = RecordingState.SUCCESS
    app._last_session_id = "new"
    RecordingStateMixin._return_to_idle_if_state(app, RecordingState.SUCCESS, "ready", "old")
    assert app.state == RecordingState.SUCCESS


def test_left_alt_only_toggles_on_solo_release():
    from audio.hotkey import pynput_keyboard as kb
    from ui.pages._settings_sections import _hotkey_display_name

    if kb is None:
        pytest.skip("pynput unavailable")
    start, stop = Mock(), Mock()
    h = HotkeyHandler(hotkey="alt_l", start_callback=start, stop_callback=stop)
    down, up = h._on_pynput_press, h._on_pynput_release
    alt = kb.Key.alt_l
    for other in (kb.Key.tab, kb.Key.shift_l, kb.Key.ctrl_l, kb.Key.f4, kb.KeyCode.from_char("d")):
        down(alt)
        down(other)
        up(other)
        up(alt)
        down(other)
        down(alt)
        up(alt)
        up(other)
    for key in (kb.Key.tab, kb.Key.ctrl_l, kb.Key.shift_l, kb.Key.alt_r):
        down(key)
        up(key)
    start.assert_not_called()
    down(alt)
    down(alt)
    start.assert_not_called()
    up(alt)
    start.assert_called_once()
    down(alt)
    down(kb.Key.tab)
    up(kb.Key.tab)
    up(alt)
    stop.assert_not_called()
    down(alt)
    up(alt)
    stop.assert_called_once()
    assert _hotkey_display_name("alt_l") == "Left Alt"


def test_left_alt_keeps_menu_closed_and_passes_tab(monkeypatch):
    user32 = Mock()
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    timer = Mock()
    monkeypatch.setattr("audio.hotkey.threading.Timer", timer)
    handler = HotkeyHandler("alt_l")
    for message, key in [(260, 164), (260, 164), (260, 9), (261, 9), (261, 164)]:
        assert handler._filter_windows_tab(message, SimpleNamespace(vkCode=key)) is True
    timer.return_value.start.assert_called_once()
    handler._mask_alt_menu()
    user32.keybd_event.assert_not_called()
    handler._alt_down = True
    handler._mask_alt_menu()
    assert user32.keybd_event.call_count == 2


def test_hidden_bar_only_appears_for_dictation(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from ui.overlay.pill_overlay import PillOverlay
    from ui.overlay.pill_state import PillState

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("ui.overlay.pill_overlay.play_haptic", lambda *_: None)
    bar = PillOverlay()
    bar.set_idle_visible(False)
    bar.show_overlay()
    assert not bar.isVisible()
    bar.set_state(PillState.RECORDING)
    bar.show_overlay()
    assert bar.isVisible()
    bar.set_state(PillState.TRANSCRIBING)
    assert bar.isVisible()
    bar.set_state(PillState.IDLE)
    assert not bar.isVisible()
    bar.close()
    assert app


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="Windows shortcut preset")
def test_left_alt_settings_persist_only_after_save(tmp_path):
    from PySide6.QtWidgets import QApplication, QPushButton

    from data.config import ConfigManager
    from ui.pages.settings_page import SettingsPage

    app = QApplication.instance() or QApplication([])
    path = str(tmp_path / "config.json")
    cfg = ConfigManager(path)
    cfg.set("hotkey", "tab")
    cfg.set("hotkey_mode", "hold")
    page = SettingsPage(cfg)
    page._load_config()
    assert not page.show_rota_bar_check.isChecked()
    next(b for b in page.findChildren(QPushButton) if b.text() == "Use Left Alt").click()
    assert cfg.get("hotkey") == "tab"
    page._save_config()
    cfg = ConfigManager(path)
    assert cfg.get("hotkey") == "alt_l"
    assert cfg.get("hotkey_mode") == "toggle"
    assert cfg.get("show_rota_bar") is False
    page.deleteLater()
    assert app
