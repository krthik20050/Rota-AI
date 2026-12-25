"""Target recovery must never guess between controls or follow focus elsewhere."""

import sys
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows controls")


@pytest.fixture
def target(monkeypatch):
    from injection import field_detector as detector

    start = dict(hwnd=10, pid=42, focused_hwnd=12, focused_class="button", is_text_field=False)
    edit = dict(start, focused_hwnd=11, focused_class="edit", is_text_field=True)
    scan = Mock(return_value=[dict(hwnd=11, class_name="edit")])
    focus = Mock()
    current = Mock(side_effect=[start, edit])
    monkeypatch.setattr(detector, "scan_for_text_inputs", scan)
    monkeypatch.setattr(detector, "_focus_editor", focus)
    monkeypatch.setattr(detector, "get_focused_field_info", current)
    return detector.capture_target, start, edit, scan, focus, current


def test_find_single_editor_before_recording(target):
    capture, start, edit, scan, focus, current = target
    current.side_effect = [start, start, edit]
    assert capture() == edit
    scan.assert_called_once_with(10)
    focus.assert_called_once_with(10, 11, 42)


@pytest.mark.parametrize("change", [{"is_secure": True}, {"is_text_field": True}, {"pid": None}])
def test_leave_existing_target_alone(target, change):
    capture, start, _, scan, focus, _ = target
    start.update(change)
    assert capture() == start
    scan.assert_not_called()
    focus.assert_not_called()


@pytest.mark.parametrize("items", [[], ["edit", "richedit50w"], ["chrome_renderwidgethosthwnd"]])
def test_no_guessing(target, items):
    capture, start, _, scan, focus, _ = target
    scan.return_value = [dict(hwnd=i, class_name=name) for i, name in enumerate(items, 11)]
    assert capture() == start
    focus.assert_not_called()


def test_changed_focus_during_scan(target):
    capture, start, _, _, focus, _ = target
    assert capture() == start
    focus.assert_not_called()


def test_focus_failed(target):
    capture, start, edit, _, _, current = target
    current.side_effect = [start, start, dict(edit, focused_hwnd=22)]
    assert capture() == start
