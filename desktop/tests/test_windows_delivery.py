"""Windows delivery contracts without touching the desktop or clipboard."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from injection.injector import TextInjector


@pytest.fixture
def delivery(monkeypatch):
    import injection.field_detector as detector
    import injection.injector as module

    clipboard = {"text": "previous"}
    user32 = SimpleNamespace(
        GetForegroundWindow=Mock(return_value=10),
        IsWindow=Mock(return_value=True),
        keybd_event=Mock(),
        SendInput=Mock(return_value=4),
        GetAsyncKeyState=Mock(return_value=0),
    )
    monkeypatch.setattr(module.ctypes, "windll", SimpleNamespace(user32=user32))
    monkeypatch.setattr(module.time, "sleep", lambda *_: None)
    monkeypatch.setattr(module, "_get_foreground_process_name", lambda: "notepad.exe")
    monkeypatch.setattr(module.pyperclip, "paste", lambda: clipboard["text"])
    monkeypatch.setattr(module.pyperclip, "copy", lambda text: clipboard.update(text=text))
    monkeypatch.setattr(detector, "restore_focus_and_click", lambda *_: True)
    monkeypatch.setattr(
        detector, "get_focused_field_info", lambda: {"hwnd": 10, "is_text_field": True}
    )
    return TextInjector(), user32, clipboard


def test_paste_attempt_is_not_delivery_confirmation(delivery):
    injector, user32, clipboard = delivery
    success, _ = injector.inject("Hello", field_info={"hwnd": 10})
    assert success
    assert injector.last_delivery_status == "attempted"
    assert user32.SendInput.call_count == 1
    assert clipboard["text"] == "Hello"


def test_stale_restore_cannot_consume_new_session(delivery):
    injector, _, clipboard = delivery
    injector.inject("first", field_info={"hwnd": 10})
    old_token = injector.clipboard_restore_token
    injector.inject("second", field_info={"hwnd": 10})
    injector.restore_clipboard(old_token)
    assert clipboard["text"] == "second"
    assert injector._pending_injection_succeeded
    injector.restore_clipboard(injector.clipboard_restore_token)
    assert clipboard["text"] == "previous"


def test_focus_change_during_paste_preparation_preserves_text(delivery):
    injector, user32, clipboard = delivery
    user32.GetForegroundWindow.side_effect = [10, 99]
    success, _ = injector.inject("Keep my words", field_info={"hwnd": 10})
    assert not success
    user32.keybd_event.assert_not_called()
    injector.restore_clipboard(injector.clipboard_restore_token)
    assert clipboard["text"] == "Keep my words"


def test_oversized_text_is_never_silently_truncated(delivery):
    injector, user32, clipboard = delivery
    text = "a" * 100001
    success, _ = injector.inject(text, field_info={"hwnd": 10})
    assert not success
    user32.keybd_event.assert_not_called()
    assert clipboard["text"] == text


@pytest.mark.parametrize("process, delay", [("winword.exe", 3000), ("mstsc.exe", 5000)])
def test_slow_targets_keep_clipboard_available(delivery, monkeypatch, process, delay):
    injector, _, _ = delivery
    monkeypatch.setattr("injection.injector._get_foreground_process_name", lambda: process)
    injector.inject("Hello", field_info={"hwnd": 10})
    assert injector.clipboard_restore_delay_ms == delay


@pytest.mark.parametrize(
    "previous, text, expected",
    [
        ("Gifts:\n• Shoes\n• Pen", "Next sentence.", "\n\nNext sentence."),
        ("Hello.", "1. Open\n2. Close", "\n\n1. Open\n2. Close"),
        ("Hello.", "Next sentence.", " Next sentence."),
        ("Hello ", "Next", "Next"),
        ("Hello\n", "Next", "Next"),
        ("Hello", ", thanks", ", thanks"),
        ("(", "Next", "Next"),
        ("", "Next", "Next"),
    ],
)
def test_spacing_at_caret(previous, text, expected):
    from injection.field_reader import space_at_caret

    assert space_at_caret(previous, text) == expected


def test_native_receipt_failure_never_replays_shortcut(delivery, monkeypatch):
    injector, user32, clipboard = delivery
    monkeypatch.setattr(injector, "_destination_matches", lambda field: True)
    monkeypatch.setattr(
        "injection.field_reader.paste_and_verify", lambda *args: False, raising=False
    )
    ok, _ = injector.inject(
        "new words",
        field_info={
            "hwnd": 10,
            "focused_hwnd": 11,
            "focused_class": "RichEditD2DPT",
            "is_text_field": True,
            "exe_name": "notepad.exe",
        },
    )
    assert not ok
    user32.SendInput.assert_not_called()
    injector.restore_clipboard()
    assert clipboard["text"] == "new words"


def test_clipboard_replaced_while_preparing_does_not_paste_stale_text(delivery, monkeypatch):
    injector, user32, clipboard = delivery

    def change(field):
        clipboard["text"] = "other copy"
        return True

    monkeypatch.setattr(injector, "_destination_matches", change)
    ok, _ = injector.inject("new words", field_info={"hwnd": 10})
    assert not ok
    user32.SendInput.assert_not_called()
    assert clipboard["text"] == "other copy"


def test_notepad_readback_marks_confirmed_without_simulated_keys(delivery, monkeypatch):
    injector, user32, _ = delivery
    monkeypatch.setattr(injector, "_destination_matches", lambda field: True)
    receipt = Mock(return_value=True)
    monkeypatch.setattr("injection.field_reader.paste_and_verify", receipt)
    ok, _ = injector.inject(
        "Test receipt",
        field_info={
            "hwnd": 10,
            "focused_hwnd": 11,
            "focused_class": "RichEditD2DPT",
            "is_text_field": True,
            "exe_name": "notepad.exe",
        },
    )
    assert ok and injector.last_delivery_status == "confirmed"
    receipt.assert_called_once_with(11, "Test receipt")
    user32.SendInput.assert_not_called()


def test_edge_missing_child_is_rechecked_without_replaying_input(delivery, monkeypatch):
    injector, user32, _ = delivery
    field = dict(
        hwnd=10,
        pid=99,
        exe_name="msedge.exe",
        is_text_field=True,
        focused_hwnd=11,
        focused_class="chrome_renderwidgethosthwnd",
    )
    snapshots = [dict(field, focused_hwnd=10, focused_class="chrome_widgetwin_1"), field, field]
    monkeypatch.setattr("injection.field_detector.get_focused_field_info", lambda: snapshots.pop(0))
    ok, _ = injector.inject("Check the weather", field_info=field)
    assert ok
    user32.SendInput.assert_called_once()


def test_edge_different_renderer_stays_blocked(delivery, monkeypatch):
    injector, user32, clipboard = delivery
    field = dict(
        hwnd=10,
        pid=99,
        exe_name="msedge.exe",
        is_text_field=True,
        focused_hwnd=11,
        focused_class="chrome_renderwidgethosthwnd",
    )
    monkeypatch.setattr(
        "injection.field_detector.get_focused_field_info", lambda: dict(field, focused_hwnd=12)
    )
    ok, _ = injector.inject("Keep this private", field_info=field)
    assert not ok and injector.last_target_issue == "control_changed"
    user32.SendInput.assert_not_called()
    assert clipboard["text"] == "Keep this private"


def test_browser_same_renderer_different_field(delivery, monkeypatch):
    injector, user32, clipboard = delivery
    field = dict(hwnd=10, exe_name="chrome.exe", uia_id=(3, 5))
    monkeypatch.setattr("injection.browser_target.spaced", lambda field, text: text)
    monkeypatch.setattr("injection.browser_target.matches", lambda field: False)
    assert not injector.inject("Reschedule the ferry.", field_info=field)[0]
    user32.SendInput.assert_not_called()
    assert clipboard["text"] == "Reschedule the ferry."


def test_browser_readback_confirms_without_replay(delivery, monkeypatch):
    injector, user32, _ = delivery
    field = dict(hwnd=10, exe_name="msedge.exe", uia_id=(2, 8))
    monkeypatch.setattr("injection.browser_target.spaced", lambda field, text: text)
    monkeypatch.setattr("injection.browser_target.matches", lambda field: True)
    values = iter(["hello", "hello world"])
    monkeypatch.setattr("injection.browser_target.value", lambda field: next(values))
    assert injector.inject("world", field_info=field)[0]
    assert injector.last_delivery_status == "confirmed"
    assert user32.SendInput.call_count == 1


def test_voice_edit_new_recording_requires_verified_range(delivery, monkeypatch):
    injector, user32, _ = delivery
    field = dict(hwnd=10, focused_hwnd=11, focused_class="edit", is_text_field=True)
    monkeypatch.setattr(injector, "_destination_matches", lambda field: True)
    monkeypatch.setattr("injection.field_reader.paste_and_verify", lambda *_: True)
    monkeypatch.setattr("injection.field_reader.caret_position", lambda hwnd: 14)
    edit = Mock(return_value=True)
    monkeypatch.setattr("injection.field_reader.replace_verified_range", edit)
    assert injector.inject("Call on Monday", "first", field)[0]
    assert injector.replace_last_injected("Monday", "Friday", "second")[0]
    edit.assert_called_once_with(11, 14, "Call on Monday", "Call on Friday")
    edit.return_value = False
    assert not injector.scratch_that("third")[0]
    user32.keybd_event.assert_not_called()


def test_unverified_paste_cannot_be_undone_by_voice(delivery):
    injector, user32, _ = delivery
    assert injector.inject("leave intact", "first", {"hwnd": 10})[0]
    assert not injector.scratch_that("first")[0]
    user32.keybd_event.assert_not_called()
