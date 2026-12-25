"""Windows UI Automation identity for browser fields sharing one renderer HWND."""

import threading
import time

_tls = threading.local()


def _client():
    if not hasattr(_tls, "automation"):
        import comtypes.client as client

        try:
            from comtypes.gen import UIAutomationClient as ui
        except ImportError:
            ui = client.GetModule("UIAutomationCore.dll")
        auto = client.CreateObject(ui.CUIAutomation8, interface=ui.IUIAutomation2)
        auto.ConnectionTimeout = 180
        auto.TransactionTimeout = 120
        _tls.automation = auto, ui
    return _tls.automation


def _identity(element):
    return tuple(element.GetRuntimeId())


def _pattern(element):
    _, ui = _client()
    return element.GetCurrentPattern(ui.UIA_TextPatternId).QueryInterface(
        ui.IUIAutomationTextPattern
    )


def _editable_group(element):
    _, ui = _client()
    return (
        element.CurrentControlType == ui.UIA_GroupControlTypeId
        and element.CurrentIsKeyboardFocusable
        and element.GetCurrentPropertyValue(ui.UIA_IsTextPatternAvailablePropertyId)
        and _pattern(element).DocumentRange.GetAttributeValue(ui.UIA_IsReadOnlyAttributeId) is False
    )


def _usable(element):
    _, ui = _client()
    if (
        not element.CurrentIsEnabled
        or not element.CurrentIsKeyboardFocusable
        or element.CurrentIsOffscreen
        or element.CurrentIsPassword
    ):
        return False
    if element.CurrentControlType == ui.UIA_ComboBoxControlTypeId:
        # Chromium exposes autocomplete editors and list-only dropdowns alike.
        # Require both an editable value and a text range before sending keys.
        return bool(
            element.GetCurrentPropertyValue(ui.UIA_IsTextPatternAvailablePropertyId)
            and element.GetCurrentPropertyValue(ui.UIA_IsValuePatternAvailablePropertyId)
            and element.GetCurrentPropertyValue(ui.UIA_ValueIsReadOnlyPropertyId) is False
        )
    if element.CurrentControlType == ui.UIA_EditControlTypeId:
        return element.GetCurrentPropertyValue(ui.UIA_ValueIsReadOnlyPropertyId) is False
    return _editable_group(element)


def _choose_editor(fields):
    _, ui = _client()
    usable = [field for field in fields if _usable(field)]
    if len(usable) == 1:
        return usable[0]

    # A chat composer alongside a separate search box is unambiguous.
    def search_box(field):
        if field.GetCurrentPropertyValue(ui.UIA_AriaRolePropertyId) == "searchbox":
            return True
        # Brave also exposes plain input placeholders through UIA HelpText.
        # Never infer purpose from text the user has typed.
        hint = field.GetCurrentPropertyValue(ui.UIA_HelpTextPropertyId)
        return isinstance(hint, str) and hint.strip().casefold().rstrip(".…") in {
            "search",
            "search chats",
            "search messages",
            "search conversations",
        }

    others = [field for field in usable if not search_box(field)]
    if len(others) == 1:
        props = others[0].GetCurrentPropertyValue(ui.UIA_AriaPropertiesPropertyId)
        if "multiline=true" in (props or "").split(";"):
            return others[0]
    return None


def _document(auto, ui, element):
    if element.CurrentControlType == ui.UIA_PaneControlTypeId:
        docs = element.FindAll(
            ui.TreeScope_Descendants,
            auto.CreatePropertyCondition(
                ui.UIA_ControlTypePropertyId, ui.UIA_DocumentControlTypeId
            ),
        )
        if docs.Length == 1:
            return docs.GetElement(0)
        visible = [
            docs.GetElement(i)
            for i in range(docs.Length)
            if not docs.GetElement(i).CurrentIsOffscreen
        ]
        return visible[0] if len(visible) == 1 else None
    # Walk up from page buttons and links. Browser toolbar controls have no document ancestor.
    walker = auto.ControlViewWalker
    for _ in range(20):
        if not element or element.CurrentControlType == ui.UIA_WindowControlTypeId:
            break
        if element.CurrentControlType == ui.UIA_DocumentControlTypeId:
            return element
        element = walker.GetParentElement(element)
    return None


def _search_scope(auto, ui, initial, start):
    # The desktop chat shell can host multiple documents, with focus in a
    # different one from the composer. Never widen a web browser to other tabs.
    if start.get("exe_name") in {"chatgpt.exe", "codex.exe"}:
        return auto.ElementFromHandle(start["hwnd"])
    return _document(auto, ui, initial)


def capture(start):
    """Only search a focused document, never browser chrome or another tab."""
    import win32gui

    blocked = dict(start, is_text_field=False)
    try:
        auto, ui = _client()
        if win32gui.GetForegroundWindow() != start["hwnd"]:
            return blocked
        element = auto.GetFocusedElement()
        if element.CurrentControlType == ui.UIA_PaneControlTypeId:
            # Cold Chromium accessibility trees can initially report only a pane.
            time.sleep(0.045)
            if win32gui.GetForegroundWindow() != start["hwnd"]:
                return blocked
            element = auto.GetFocusedElement()
        if element.CurrentIsPassword:
            return dict(blocked, is_secure=True)
        initial = element
        if not _usable(initial):
            if initial.CurrentControlType == ui.UIA_EditControlTypeId:
                return blocked
            document = _search_scope(auto, ui, initial, start)
            if document is None:
                return blocked
            condition = auto.CreatePropertyCondition(
                ui.UIA_ControlTypePropertyId, ui.UIA_EditControlTypeId
            )
            autocomplete = auto.CreateAndCondition(
                auto.CreatePropertyCondition(
                    ui.UIA_ControlTypePropertyId, ui.UIA_ComboBoxControlTypeId
                ),
                auto.CreatePropertyCondition(ui.UIA_IsTextPatternAvailablePropertyId, True),
            )
            condition = auto.CreateOrCondition(condition, autocomplete)
            groups = auto.CreateAndCondition(
                auto.CreatePropertyCondition(
                    ui.UIA_ControlTypePropertyId, ui.UIA_GroupControlTypeId
                ),
                auto.CreatePropertyCondition(ui.UIA_IsKeyboardFocusablePropertyId, True),
            )
            groups = auto.CreateAndCondition(
                groups, auto.CreatePropertyCondition(ui.UIA_IsTextPatternAvailablePropertyId, True)
            )
            fields = document.FindAll(
                ui.TreeScope_Descendants, auto.CreateOrCondition(condition, groups)
            )
            if fields.Length > 25:
                # Long forms may have many hidden controls. Filter in the provider.
                visible = auto.CreatePropertyCondition(ui.UIA_IsOffscreenPropertyId, False)
                enabled = auto.CreatePropertyCondition(ui.UIA_IsEnabledPropertyId, True)
                fields = document.FindAll(
                    ui.TreeScope_Descendants,
                    auto.CreateAndCondition(
                        auto.CreateOrCondition(condition, groups),
                        auto.CreateAndCondition(visible, enabled),
                    ),
                )
            if fields.Length > 25:
                return blocked
            candidate = _choose_editor(fields.GetElement(i) for i in range(fields.Length))
            if candidate is None or win32gui.GetForegroundWindow() != start["hwnd"]:
                return blocked
            if not auto.CompareElements(initial, auto.GetFocusedElement()):
                return blocked
            candidate.SetFocus()
            for _ in range(5):
                element = auto.GetFocusedElement()
                if auto.CompareElements(candidate, element):
                    break
                time.sleep(0.012)
            else:
                return blocked
        if not _usable(element) or win32gui.GetForegroundWindow() != start["hwnd"]:
            return blocked
        identity = _identity(element)
        return dict(start, uia_id=identity, is_text_field=True) if identity else blocked
    except Exception:
        return blocked


def _same_field(field):
    auto, ui = _client()
    element = auto.GetFocusedElement()
    if _identity(element) == field["uia_id"] and _usable(element):
        return element


def matches(field):
    try:
        return _same_field(field) is not None
    except Exception:
        return False


def value(field):
    """Transient comparison only. Never log, store or send browser field contents."""
    try:
        element = _same_field(field)
        if element is not None:
            _, ui = _client()
            if element.GetCurrentPropertyValue(ui.UIA_IsValuePatternAvailablePropertyId):
                text = element.GetCurrentPropertyValue(ui.UIA_ValueValuePropertyId)
            else:
                text = _pattern(element).DocumentRange.GetText(32001)
            if isinstance(text, str) and len(text) <= 32000:
                return text.replace("\r\n", "\n")
    except Exception:
        pass
    return None


def confirmed(field, before, text):
    if before is None:
        return False
    expected = text.replace("\r\n", "\n")
    for delay in (0, 0.015, 0.025):
        if delay:
            time.sleep(delay)
        after = value(field)
        if after is None:
            break
        if after != before:
            return after.count(expected) > before.count(expected)
    return False


def spaced(field, text):
    """Inspect only the preceding character at a collapsed browser selection."""
    from injection.field_reader import space_at_caret

    try:
        element = _same_field(field)
        if element is None:
            return text
        selection = _pattern(element).GetSelection()
        if selection.Length != 1:
            return text
        span = selection.GetElement(0)
        if span.CompareEndpoints(0, span, 1) != 0:
            return text
        if span.MoveEndpointByUnit(0, 0, -1) == -1:
            return space_at_caret(span.GetText(2), text)
    except Exception:
        pass
    return text
