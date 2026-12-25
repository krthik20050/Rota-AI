"""
Resolve a Windows editor once at hotkey press without moving the mouse.
Windows-only best-effort — never raises.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import time
from typing import Any

# Load pointer-width-correct bindings shared with injection.
from injection import windows_input as _windows_input  # noqa: F401
from utils.log import get_logger

logger = get_logger(__name__)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


class GUITHREADINFO(ctypes.Structure):
    """Maps to GUITHREADINFO from winuser.h for reliable cross-thread focus query."""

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


user32.GetWindowThreadProcessId.argtypes = [
    ctypes.wintypes.HWND,
    ctypes.POINTER(ctypes.wintypes.DWORD),
]
user32.GetWindowThreadProcessId.restype = ctypes.wintypes.DWORD
user32.GetGUIThreadInfo.argtypes = [ctypes.wintypes.DWORD, ctypes.POINTER(GUITHREADINFO)]
user32.GetGUIThreadInfo.restype = ctypes.wintypes.BOOL
user32.GetWindowTextW.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowEnabled.argtypes = [ctypes.wintypes.HWND]
user32.GetWindowLongW.argtypes = [ctypes.wintypes.HWND, ctypes.c_int]


# Process names — these always have an editable text context (browser, Electron)
_BROWSER_AND_ELECTRON = frozenset(
    {
        "chrome.exe",
        "msedge.exe",
        "firefox.exe",
        "brave.exe",
        "opera.exe",
        "obsidian.exe",
        "notion.exe",
        "slack.exe",
        "discord.exe",
        "code.exe",
        "cursor.exe",
        "teams.exe",
        "telegram.exe",
        "whatsapp.exe",
        "figma.exe",
        "zoom.exe",
        "mattermost.exe",
        "linear.exe",
    }
)

# Win32 class names that are clearly NOT text-input controls.
# If the focused class is one of these, we know no text field is focused.
# Everything else (including unknown classes) is treated as a potential text field.
_NON_TEXT_CLASSES = frozenset(
    {
        "button",
        "#32768",
        "#32769",
        "combobox",
        "listbox",
        "scrollbar",
        "static",
        "tooltips_class32",
        "toolbar",
        "toolbarwindow32",
        "statusbar",
        "msctls_statusbar32",
        "systreeview32",
        "syslistview32",
        "treeview",
        "listview",
        "tabcontrol",
        "systabcontrol32",
        "progressbar",
        "msctls_progress32",
        "trackbar",
        "msctls_trackbar32",
        "spin",
        "msctls_updown32",
        "animate_class",
        "sysanimate32",
        "datetimepick_class",
        "monthcal_class",
        "sysmonthcal32",
        "sysdatetimepick32",
        "ipaddress",
        "sysipaddress32",
    }
)


def get_focused_field_info() -> dict[str, Any]:
    """
    Capture the current foreground window and (best-effort) focused control.

    Strategy: assume is_text_field=True unless we positively identify a
    non-text control. This avoids false "no text field" warnings for apps
    with custom or unknown window classes.
    """
    try:
        import psutil
    except Exception:
        psutil = None  # type: ignore[assignment]

    result: dict[str, Any] = {
        "hwnd": None,
        "pid": None,
        "window_title": "",
        "exe_name": "",
        "cursor_x": 0,
        "cursor_y": 0,
        "is_text_field": True,  # optimistic default — warn only on confirmed non-text
        "focused_class": "",
        "focused_hwnd": None,
        "captured_at": time.time(),
    }

    try:
        hwnd = user32.GetForegroundWindow()
        result["hwnd"] = hwnd if hwnd else None
        if not hwnd:
            result["is_text_field"] = False
            return result

        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        result["window_title"] = buf.value

        pid_dword = ctypes.wintypes.DWORD(0)
        foreground_tid = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_dword))
        result["pid"] = int(pid_dword.value)

        exe_name = ""
        if psutil:
            try:
                proc = psutil.Process(pid_dword.value)
                exe_name = proc.name().lower()
                result["exe_name"] = exe_name
            except Exception:
                pass

        point = ctypes.wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        result["cursor_x"] = int(point.x)
        result["cursor_y"] = int(point.y)

        # Use GetGUIThreadInfo — more reliable than AttachThreadInput+GetFocus
        focused_hwnd = 0
        if foreground_tid:
            gti = GUITHREADINFO()
            gti.cbSize = ctypes.sizeof(GUITHREADINFO)
            if user32.GetGUIThreadInfo(foreground_tid, ctypes.byref(gti)):
                focused_hwnd = gti.hwndFocus or gti.hwndActive or 0

        if focused_hwnd:
            result["focused_hwnd"] = int(focused_hwnd)
            class_buf = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(focused_hwnd, class_buf, 256)
            class_name = class_buf.value.lower()
            result["focused_class"] = class_name
            # ES_PASSWORD identifies protected classic Win32 edit controls.
            # Renderer-hosted secure fields still need native platform testing.
            if class_name == "edit" or class_name.startswith("richedit"):
                style = user32.GetWindowLongW(focused_hwnd, -16)
                result["is_secure"] = bool(style & 0x20)
                if style & 0x800 or not user32.IsWindowEnabled(focused_hwnd):
                    result["is_text_field"] = False

            # Only mark as NOT a text field if we positively identify a non-text class
            if class_name and any(
                nc == class_name or class_name.startswith(nc) for nc in _NON_TEXT_CLASSES
            ):
                result["is_text_field"] = False
        # If focused_hwnd is 0 (e.g. UWP, sandboxed renderer), keep is_text_field=True
        # — the user likely clicked into something before pressing the hotkey.

    except Exception as e:
        logger.warning("field_detection_error", error=str(e))

    return result


def restore_focus_and_click(field_info: dict[str, Any] | None) -> bool:
    """Compatibility check: never activate another window or move the caret."""
    if not field_info or not field_info.get("hwnd"):
        return False
    try:
        current = get_focused_field_info()
        return bool(
            current.get("hwnd") == field_info["hwnd"]
            and (not field_info.get("pid") or current.get("pid") == field_info["pid"])
            and (
                not field_info.get("focused_hwnd")
                or current.get("focused_hwnd") == field_info["focused_hwnd"]
            )
        )
    except Exception:
        return False


def warn_no_text_field_banner(exe_name: str) -> None:
    """Audible + logged heads-up when no text field is detected."""
    logger.warning("no_text_field_detected", exe_name=exe_name or "unknown")
    try:
        user32.MessageBeep(0x00000030)  # MB_ICONWARNING
    except Exception:
        pass


def _native_edit(name):
    return name == "edit" or name.startswith("richedit")


def scan_for_text_inputs(hwnd):
    """Count all visible native editors, even if one is protected or read-only."""
    import win32gui

    found = []

    def visit(child, _):
        name = win32gui.GetClassName(child).lower()
        if _native_edit(name) and win32gui.IsWindowVisible(child):
            found.append({"hwnd": child, "class_name": name})
        return True

    win32gui.EnumChildWindows(hwnd, visit, None)
    return found


def _focus_editor(parent, child, pid):
    import win32api
    import win32gui
    import win32process

    thread, owner = win32process.GetWindowThreadProcessId(child)
    if owner != pid or not win32gui.IsChild(parent, child):
        return
    if not win32gui.IsWindowEnabled(child) or not win32gui.IsWindowVisible(child):
        return
    if not _native_edit(win32gui.GetClassName(child).lower()):
        return
    # ES_PASSWORD, ES_READONLY. Do not touch protected or read-only controls.
    if win32gui.GetWindowLong(child, -16) & 0x820:
        return
    caller = win32api.GetCurrentThreadId()
    if caller != thread:
        win32process.AttachThreadInput(caller, thread, True)
    try:
        if win32gui.GetForegroundWindow() == parent:
            win32gui.SetFocus(child)
    finally:
        if caller != thread:
            win32process.AttachThreadInput(caller, thread, False)


def capture_target():
    """Recover only before recording. Never retarget a completed dictation."""
    start = get_focused_field_info()
    hwnd = start.get("hwnd")
    if not hwnd or not start.get("pid") or start.get("is_secure"):
        return start
    kind = start.get("focused_class", "")
    if start.get("exe_name") in {
        "chrome.exe",
        "msedge.exe",
        "brave.exe",
        "codex.exe",
        "chatgpt.exe",
        "slack.exe",
        "discord.exe",
    }:
        from injection.browser_target import capture

        return capture(start, user32.GetForegroundWindow)
    if _native_edit(kind) or (start.get("is_text_field") and start.get("focused_hwnd") != hwnd):
        return start
    if start.get("exe_name") in _BROWSER_AND_ELECTRON or kind in {"#32768", "#32769"}:
        return start
    fallback = start
    try:
        inputs = scan_for_text_inputs(hwnd)
        if not inputs:
            return start
        fallback = dict(start, is_text_field=False)
        if len(inputs) != 1 or not _native_edit(inputs[0]["class_name"]):
            return fallback
        current = get_focused_field_info()
        if any(current.get(k) != start.get(k) for k in ("hwnd", "pid", "focused_hwnd")):
            return fallback
        child = inputs[0]["hwnd"]
        _focus_editor(hwnd, child, start["pid"])
        result = get_focused_field_info()
        if (
            result.get("hwnd") == hwnd
            and result.get("pid") == start["pid"]
            and result.get("focused_hwnd") == child
            and _native_edit(result.get("focused_class", ""))
        ):
            return result
    except Exception:
        logger.debug("editor_discovery_failed", exc_info=True)
    return fallback
