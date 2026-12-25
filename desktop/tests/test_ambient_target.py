from types import SimpleNamespace

import pytest


def test_pick_visible_editor(monkeypatch):
    from injection import browser_target as bt

    monkeypatch.setattr(bt, "_usable", lambda el: el.enabled)
    monkeypatch.setattr(
        bt,
        "_client",
        lambda: (
            None,
            SimpleNamespace(
                UIA_AriaRolePropertyId=1, UIA_AriaPropertiesPropertyId=2, UIA_HelpTextPropertyId=3
            ),
        ),
    )

    def item(role, multiline=False, enabled=True):
        return SimpleNamespace(
            enabled=enabled,
            GetCurrentPropertyValue=lambda key: (
                role if key == 1 else ("multiline=true" if multiline else "multiline=false")
            ),
        )

    chat = item("textbox", True)
    search = item("searchbox")
    assert bt._choose_editor([item("textbox", enabled=False), chat]) is chat
    assert bt._choose_editor([search, chat]) is chat
    assert bt._choose_editor([chat, item("textbox")]) is None
    assert bt._choose_editor([search, item("textbox")]) is None
    assert bt._choose_editor([]) is None


@pytest.mark.parametrize("cue", ["start", "stop", "done", "error"])
def test_cues_have_smooth_edges(cue):
    import numpy as np

    from ui.overlay.animation_utils import SAMPLE_RATE, _cue

    data = _cue(cue)
    assert 0.15 <= len(data) / SAMPLE_RATE <= 0.4
    assert 0.01 < np.max(abs(data)) < 0.07
    assert max(abs(data[0]), abs(data[-1])) < 1e-6
    assert np.max(abs(np.diff(data))) < 0.01


@pytest.mark.parametrize("focus_changed", [False, True])
def test_button_to_editor_requires_stable_focus(monkeypatch, focus_changed):
    import sys
    from unittest.mock import MagicMock

    from injection import browser_target as bt

    monkeypatch.setitem(sys.modules, "win32gui", SimpleNamespace(GetForegroundWindow=lambda: 9))
    auto, ui = MagicMock(), MagicMock()
    button = MagicMock(CurrentIsPassword=False, CurrentControlType=50000)
    doc = MagicMock(CurrentControlType=ui.UIA_DocumentControlTypeId)
    editor = MagicMock(CurrentIsPassword=False, CurrentControlType=ui.UIA_EditControlTypeId)
    editor.GetRuntimeId.return_value = (6, 72)
    fields = doc.FindAll.return_value
    fields.Length = 1
    fields.GetElement.return_value = editor
    auto.ControlViewWalker.GetParentElement.return_value = doc
    auto.GetFocusedElement.side_effect = [button, MagicMock() if focus_changed else button, editor]
    auto.CompareElements.side_effect = lambda a, b: a is b
    monkeypatch.setattr(bt, "_client", lambda: (auto, ui))
    monkeypatch.setattr(bt, "_usable", lambda el: el is editor)
    result = bt.capture({"hwnd": 9})
    if focus_changed:
        editor.SetFocus.assert_not_called()
        assert not result["is_text_field"]
    else:
        editor.SetFocus.assert_called_once()
        assert result["uia_id"] == (6, 72)


def test_desktop_scope_includes_the_single_composer_across_embedded_documents(monkeypatch):
    from unittest.mock import Mock

    from injection import browser_target as bt

    auto, ui, focused = Mock(), Mock(), Mock()
    focused.CurrentControlType = ui.UIA_PaneControlTypeId
    focused.FindAll.return_value.Length = 2
    root = auto.ElementFromHandle.return_value
    assert bt._search_scope(auto, ui, focused, {"exe_name": "chatgpt.exe", "hwnd": 71}) is root
    auto.ElementFromHandle.assert_called_once_with(71)
    assert bt._search_scope(auto, ui, focused, {"exe_name": "chrome.exe", "hwnd": 71}) is None


def test_brave_generic_search_next_to_composer(monkeypatch):
    from injection import browser_target as bt

    ui = SimpleNamespace(
        UIA_AriaRolePropertyId=1, UIA_AriaPropertiesPropertyId=2, UIA_HelpTextPropertyId=3
    )
    monkeypatch.setattr(bt, "_client", lambda: (None, ui))
    monkeypatch.setattr(bt, "_usable", lambda el: True)

    def editor(hint, multi=False):
        return SimpleNamespace(
            GetCurrentPropertyValue=lambda key: {
                1: "textbox",
                2: "multiline=true" if multi else "multiline=false",
                3: hint,
            }[key]
        )

    composer = editor("Message", True)
    assert bt._choose_editor([editor("Search"), composer]) is composer
    assert bt._choose_editor([editor("Research title"), composer]) is None
    assert bt._choose_editor([editor("Search"), composer, editor("Subject")]) is None


@pytest.mark.parametrize(
    "text, value, readonly, expected",
    [
        (True, True, False, True),
        (False, True, False, False),
        (True, False, False, False),
        (True, True, True, False),
    ],
)
def test_brave_autocomplete_requires_writable_text(monkeypatch, text, value, readonly, expected):
    from injection import browser_target as bt

    ui = SimpleNamespace(
        UIA_EditControlTypeId=50004,
        UIA_ComboBoxControlTypeId=50003,
        UIA_IsValuePatternAvailablePropertyId=30043,
        UIA_IsTextPatternAvailablePropertyId=30040,
        UIA_ValueIsReadOnlyPropertyId=30046,
    )
    monkeypatch.setattr(bt, "_client", lambda: (None, ui))
    element = SimpleNamespace(
        CurrentControlType=50003,
        CurrentIsEnabled=True,
        CurrentIsKeyboardFocusable=True,
        CurrentIsPassword=False,
        CurrentIsOffscreen=False,
        GetCurrentPropertyValue=lambda key: {30043: value, 30040: text, 30046: readonly}[key],
    )
    assert bt._usable(element) is expected
    element.CurrentIsPassword = True
    assert not bt._usable(element)
