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
