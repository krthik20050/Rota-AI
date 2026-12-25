"""
Field text reader — reads existing text from the focused window before injection.

Uses a layered approach (best → fallback):
1. UIA via pywin32 (Chrome, VS Code, Electron, WPF — modern apps)
2. WM_GETTEXT via ctypes (Notepad, terminals, Qt/WinForms — standard controls)
3. Empty string (graceful degradation)

All wrapped in try/except so failure never blocks the pipeline.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import re
import sys
import threading

# WM_GETTEXT constant
WM_GETTEXT = 0x000D

_user32 = None
_uia_tls = threading.local()


def _ensure_user32():
    global _user32
    if _user32 is None and sys.platform == "win32":
        try:
            _user32 = ctypes.windll.user32
        except Exception:
            pass
    return _user32


def read_focused_field_text(max_chars: int = 500) -> str:
    """
    Read the existing text from the currently focused text field.

    Strategy (tried in order):
    1. UIA via pywin32 (Chrome, VS Code, Electron, WPF — modern apps)
    2. WM_GETTEXT via ctypes (Notepad, terminals, Qt/WinForms — standard controls)
    3. Returns empty string (graceful degradation)

    Args:
        max_chars: Maximum characters to read (default 500, capped for safety)

    Returns:
        The text content of the focused field, or empty string.
    """
    if sys.platform != "win32":
        return ""

    # Layer 1: UIA (Chrome, VS Code, Electron, WPF — the modern web)
    result = _read_focused_field_text_uia(max_chars)
    if result:
        return result

    # Layer 2: WM_GETTEXT (standard Win32 controls)
    return _read_focused_field_text_wm(max_chars)


def _read_focused_field_text_uia(max_chars: int = 500) -> str:
    """
    Read field text using UI Automation (Chrome, VS Code, Electron, WPF).

    Uses pywin32's win32com.client to access the UIA COM API.
    Returns empty string on any failure so callers fall back to WM_GETTEXT.

    Args:
        max_chars: Maximum characters to read.

    Returns:
        The text content, or empty string.
    """
    if sys.platform != "win32":
        return ""

    try:
        from win32com.client import Dispatch

        automation = getattr(_uia_tls, "automation", None)
        if automation is None:
            automation = Dispatch("UIAutomation.UIAutomationClient.CUIAutomation")
            _uia_tls.automation = automation
        if automation is None:
            return ""

        try:
            focused = automation.GetFocusedElement()
        except Exception:
            # Refresh cached COM proxy once if the apartment/handle became stale.
            automation = Dispatch("UIAutomation.UIAutomationClient.CUIAutomation")
            _uia_tls.automation = automation
            focused = automation.GetFocusedElement() if automation is not None else None
        if focused is None:
            return ""

        # Try ValuePattern (plain text inputs — most common)
        try:
            value_pattern = focused.GetCurrentPattern(10002)
            if value_pattern:
                text = value_pattern.CurrentValue
                if text and text.strip():
                    return text.strip()[:max_chars]
        except Exception:
            pass

        # Try TextPattern (rich text editors, code editors)
        try:
            text_pattern = focused.GetCurrentPattern(10014)
            if text_pattern:
                doc_range = text_pattern.DocumentRange
                if doc_range:
                    text = doc_range.GetText(max_chars)
                    if text and text.strip():
                        return text.strip()[:max_chars]
        except Exception:
            pass

        # Try Name property (some controls expose content here)
        try:
            name = focused.CurrentName
            if name and name.strip() and len(name) > 5:
                return name.strip()[:max_chars]
        except Exception:
            pass

        return ""

    except Exception:
        return ""


def _read_focused_field_text_wm(max_chars: int = 500) -> str:
    """
    Read field text using WM_GETTEXT via ctypes (standard Win32 controls).

    Covers Notepad, WordPad, Outlook compose, terminals, many Qt/WinForms
    apps that use standard EDIT/RichEdit controls.

    Args:
        max_chars: Maximum characters to read (default 500, capped at 1000)

    Returns:
        The text content, or empty string.
    """
    user32 = _ensure_user32()
    if user32 is None:
        return ""

    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""

        foreground_tid = user32.GetWindowThreadProcessId(hwnd, None)
        if not foreground_tid:
            return ""

        class GUITHREADINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", ctypes.wintypes.DWORD),
                ("flags", ctypes.wintypes.DWORD),
                ("hwndActive", ctypes.wintypes.HWND),
                ("hwndFocus", ctypes.wintypes.HWND),
                ("hwndCapture", ctypes.wintypes.HWND),
                ("hwndMenuOwner", ctypes.wintypes.HWND),
                ("hwndMoveSize", ctypes.wintypes.HWND),
                ("hwndCaret", ctypes.wintypes.HWND),
                ("rcCaret", ctypes.wintypes.RECT),
            ]

        gti = GUITHREADINFO()
        gti.cbSize = ctypes.sizeof(GUITHREADINFO)
        if not user32.GetGUIThreadInfo(foreground_tid, ctypes.byref(gti)):
            return ""

        focused_hwnd = gti.hwndFocus
        if not focused_hwnd:
            return ""

        buf_size = min(max_chars + 1, 1001)
        buf = ctypes.create_unicode_buffer(buf_size)
        chars_copied = user32.SendMessageW(focused_hwnd, WM_GETTEXT, buf_size, buf)

        if chars_copied > 0:
            text = buf.value.strip()
            if text:
                return text

        title_buf = ctypes.create_unicode_buffer(buf_size)
        chars_copied = user32.GetWindowTextW(focused_hwnd, title_buf, buf_size)
        if chars_copied > 0:
            text = title_buf.value.strip()
            if text:
                return text

        return ""
    except Exception:
        return ""


def space_at_caret(previous: str, text: str) -> str:
    """Add a separator only at a word boundary, preserving explicit whitespace."""
    if not previous or not text or previous[-1].isspace() or text[0].isspace():
        return text
    if previous[-1] in "([{/<@#-" or text[0] in ".,;:!?%)]}>/’'":
        return text
    marker = r"^[ \t]*(?:[•*-]|\d+[.)])[ \t]+"
    last_line = previous.rsplit("\n", 1)[-1]
    if re.match(marker, last_line) or ("\n" in text and re.search(marker, text, re.M)):
        return "\n\n" + text
    return " " + text


def paste_and_verify(hwnd: int, text: str) -> bool:
    """Insert once into a validated Notepad editor and read back the changed range."""
    import win32gui

    def query(message, size=0, buffer=0):
        return win32gui.SendMessageTimeout(hwnd, message, size, buffer, 2, 150)[1]

    # EM_GETSEL pointers avoid the packed return value's 64K limit.
    def selection():
        start, end = ctypes.c_uint(), ctypes.c_uint()
        query(0xB0, ctypes.addressof(start), ctypes.addressof(end))
        return start.value, end.value

    def normalized(value):
        return value.replace("\r\n", "\n").replace("\r", "\n")

    try:
        start, _ = selection()
        expected = normalized(text).encode("utf-16-le")
        replacement = ctypes.create_unicode_buffer(normalized(text).replace("\n", "\r\n"))
        query(0xC2, 1, ctypes.addressof(replacement))  # EM_REPLACESEL, allow undo
        caret, end = selection()
        if caret != end or caret <= start:
            return False
        # RichEdit counts paragraph breaks as one unit, WM_GETTEXT may return two.
        buffer = ctypes.create_unicode_buffer(2 * caret + 2)
        query(WM_GETTEXT, len(buffer), ctypes.addressof(buffer))
        content = normalized(buffer.value).encode("utf-16-le", "surrogatepass")
        return content[2 * start : 2 * start + len(expected)] == expected
    except Exception:
        # A timeout may have occurred after insertion. Never replay the paste.
        return False


def text_for_insertion(field: dict, text: str) -> str:
    """Use the current caret, never the end of a stale or truncated field snapshot."""
    hwnd = field.get("focused_hwnd")
    kind = (field.get("focused_class") or "").lower()
    if not hwnd or field.get("is_secure") or not field.get("is_text_field"):
        return text
    user32 = _ensure_user32()
    if not user32 or user32.GetForegroundWindow() != field.get("hwnd"):
        return text
    if kind != "edit" and not kind.startswith("richedit"):
        return text
    try:
        import win32gui

        # Standard edit messages are marshalled across processes by Windows.
        def query(message, size=0, buffer=0):
            return win32gui.SendMessageTimeout(hwnd, message, size, buffer, 2, 80)[1]

        selection = query(0xB0)  # EM_GETSEL
        position = selection & 0xFFFF
        if not position or position == 0xFFFF or position != selection >> 16:
            return text
        buffer = ctypes.create_unicode_buffer(2 * position + 2)
        count = query(WM_GETTEXT, len(buffer), ctypes.addressof(buffer))
        if count < position:
            return text
        content = buffer.value
        if kind.startswith("richedit"):
            content = content.replace("\r\n", "\n")
        units = content.encode("utf-16-le", "surrogatepass")
        previous = units[: position * 2].decode("utf-16-le", "ignore")
        return space_at_caret(previous, text)
    except Exception:
        # Unsupported or unresponsive controls still receive the original text.
        return text


# Expose standard plat field-reader alias used by hotkey_mixin.get_field_text()
get_field_text = read_focused_field_text


def caret_position(hwnd):
    """Use the full UTF-16 offset. A selection is never a voice-edit target."""
    import win32gui

    try:
        start, end = ctypes.c_uint(), ctypes.c_uint()
        win32gui.SendMessageTimeout(
            hwnd, 0xB0, ctypes.addressof(start), ctypes.addressof(end), 2, 100
        )
        return start.value if start.value == end.value else None
    except Exception:
        return None


def replace_verified_range(hwnd, caret, previous, replacement):
    """Replace only the exact suffix just dictated. One undoable native edit."""
    import win32gui

    if caret is None or caret > 500000 or not previous or caret_position(hwnd) != caret:
        return False
    try:

        def query(message, w, param):
            return win32gui.SendMessageTimeout(hwnd, message, w, param, 2, 100)[1]

        rich = win32gui.GetClassName(hwnd).lower().startswith("richedit")

        def units(value):
            value = value.replace("\r\n", "\n").replace("\r", "\n")
            if not rich:
                value = value.replace("\n", "\r\n")
            return value.encode("utf-16-le", "surrogatepass")

        buf = ctypes.create_unicode_buffer(2 * caret + 2)
        query(WM_GETTEXT, len(buf), ctypes.addressof(buf))
        old = units(previous)
        start = caret - len(old) // 2
        if start < 0 or units(buf.value)[2 * start : 2 * caret] != old:
            return False
        if caret_position(hwnd) != caret or win32gui.GetWindowLong(hwnd, -16) & 0x820:
            return False
        query(0xB1, start, caret)  # EM_SETSEL
        new = ctypes.create_unicode_buffer(replacement.replace("\r\n", "\n").replace("\n", "\r\n"))
        query(0xC2, 1, ctypes.addressof(new))
        return caret_position(hwnd) == start + len(units(replacement)) // 2
    except Exception:
        return False
