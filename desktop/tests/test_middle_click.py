from types import SimpleNamespace
from unittest.mock import Mock

from audio.hotkey import HotkeyHandler


def test_middle_click_toggle_suppresses_only_middle_button():
    events = []
    handler = HotkeyHandler(
        hotkey="mouse_middle",
        mode="toggle",
        start_callback=lambda: events.append("start"),
        stop_callback=lambda: events.append("stop"),
    )
    listener = Mock()
    handler._mouse_listener = listener
    physical = SimpleNamespace(flags=0)
    for message in (0x200, 0x201, 0x204, 0x20A, 0x20E):
        handler._filter_middle_click(message, physical)
    handler._filter_middle_click(0x207, SimpleNamespace(flags=1))
    listener.suppress_event.assert_not_called()
    assert events == []
    for message in (0x207, 0x207, 0x208, 0x207, 0x208):
        handler._filter_middle_click(message, physical)
    assert events == ["start", "stop"]
    assert listener.suppress_event.call_count == 5
    handler.stop_listening()
    listener.stop.assert_called_once()
    handler._filter_middle_click(0x207, physical)
    assert events == ["start", "stop"]


def test_middle_click_after_cancel_starts_next_dictation():
    start = Mock()
    handler = HotkeyHandler(hotkey="mouse_middle", start_callback=start)
    handler._mouse_listener = Mock()
    for _ in range(2):
        handler._filter_middle_click(0x207, SimpleNamespace(flags=0))
        handler.reset_recording()
        handler._filter_middle_click(0x208, SimpleNamespace(flags=0))
    assert start.call_count == 2
