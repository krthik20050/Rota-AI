import ctypes
import ctypes.wintypes
import re
import time

import pyperclip
import structlog

from injection.windows_input import send_paste_once

logger = structlog.get_logger(__name__)

# SECURITY: Maximum injection length to prevent abuse
# Raised from 5000 → 100000 after user reports of long transcription data loss.
# Very long text (~100K chars = ~15-20 min dictation) is still injected via
# clipboard + Ctrl+V which works reliably in modern apps. The old 5000 limit
# silently discarded user data.
_MAX_INJECT_LENGTH = 100000  # characters

# SECURITY: Terminal process names — injecting here can execute arbitrary commands
_TERMINAL_PROCESS_NAMES = frozenset(
    {
        "cmd.exe",
        "powershell.exe",
        "pwsh.exe",
        "wt.exe",
        "windowsterminal.exe",
        "bash.exe",
        "sh.exe",
        "python.exe",
        "python3.exe",
        "pythonw.exe",
        "node.exe",
        "git-bash.exe",
        "mintty.exe",
    }
)


def _get_foreground_process_name() -> str:
    """Return the exe name of the foreground window's process (lowercase), or ''."""
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = ctypes.wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value
        )
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = ctypes.wintypes.DWORD(512)
            ctypes.windll.kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
            exe = buf.value
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
        return exe.split("\\")[-1].lower() if exe else ""
    except Exception:
        return ""


"""
Text injection module — injects text into the active window via clipboard + Ctrl+V.

SECURITY CONSIDERATIONS:
- This module can inject arbitrary text into ANY application that has focus.
- If the transcription/AI pipeline is compromised (prompt injection), this becomes
  a code execution vector (terminal commands, SQL, URLs, etc.).
- Mitigations: max injection length, clipboard restore, target window validation
- TODO: Add target application allowlist, warn before injecting into terminals
"""


class TextInjector:
    """
    Injects text into the active window via clipboard + Ctrl+V.

    WHY no caret check: GetGUIThreadInfo only detects Win32 carets.
    Chrome, Firefox, VS Code, Electron, and Windows Terminal all use
    their own text models — hwndCaret is always 0 in those apps.
    Checking for it silently blocks injection in 90% of real targets.
    Instead we just paste. If nothing is focused, Ctrl+V is a no-op.
    """

    def __init__(self) -> None:
        self._last_undo_content: str | None = None
        self._last_injected_text: str | None = None
        self._last_injected_field_info: dict | None = None
        self._last_injected_hwnd: int | None = None
        self._last_injected_correlation_id: str | None = None
        self.clipboard_restore_token = 0
        self.clipboard_restore_delay_ms = 800
        self.last_delivery_status = "none"

    def _has_active_window(self):
        try:
            return bool(ctypes.windll.user32.GetForegroundWindow())
        except Exception:
            logger.exception("foreground_window_check_failed")
            return False

    def is_text_field_active(self):
        """Compatibility method for diagnostic tools. Returns True if any window is active."""
        return self._has_active_window()

    def _clipboard_sequence(self):
        try:
            value = ctypes.windll.user32.GetClipboardSequenceNumber()
            return value if isinstance(value, int) else None
        except Exception:
            return None

    def _destination_matches(self, field_info):
        """Validate the captured destination without activation or caret movement."""
        from injection.field_detector import get_focused_field_info

        self.last_target_issue = ""
        target = (field_info or {}).get("hwnd")
        browser = bool((field_info or {}).get("uia_id")) or (field_info or {}).get(
            "exe_name", ""
        ).lower() in {
            "msedge.exe",
            "chrome.exe",
            "brave.exe",
        }

        def blocked(reason):
            self.last_target_issue = reason
            logger.info("paste_target_blocked", reason=reason, browser=browser)
            return False

        if not target or not ctypes.windll.user32.IsWindow(target):
            return blocked("window_closed")
        original = field_info.get("focused_hwnd")
        # Chromium sometimes exposes its top-level window between focus updates.
        # Wait only for the identical control and never activate a window or replay input.
        for attempt in range(4):
            if ctypes.windll.user32.GetForegroundWindow() != target:
                return blocked("foreground_changed")
            current = get_focused_field_info()
            if current.get("hwnd") != target:
                return blocked("window_changed")
            if current.get("is_secure") or current.get("is_text_field") is False:
                return blocked("not_editable")
            if field_info.get("pid") and current.get("pid") != field_info["pid"]:
                return blocked("process_changed")
            focused = current.get("focused_hwnd")
            if not original or focused == original or (browser and field_info.get("uia_id")):
                if field_info.get("uia_id"):
                    from injection.browser_target import matches

                    if not matches(field_info):
                        return blocked("browser_field_changed")
                if attempt:
                    logger.info("paste_target_recovered", retries=attempt)
                return True
            if not browser or focused not in (None, 0, target):
                return blocked("control_changed")
            if attempt < 3:
                time.sleep(0.025)
        return blocked("focus_unavailable")

    def inject(
        self,
        text: str,
        correlation_id: str | None = None,
        field_info: dict | None = None,
        use_paste_shortcut: bool = True,
    ) -> tuple[bool, str]:
        """Send one paste to the unchanged captured target; otherwise preserve text."""
        if not text:
            return False, "No text to inject"
        self.clipboard_restore_token += 1
        self.last_delivery_status = "failed"
        self._edit_caret = None
        previous_clipboard = None
        succeeded = False
        try:
            previous_clipboard = pyperclip.paste()
            sequence = self._clipboard_sequence()
            if (
                getattr(self, "_pending_injection_succeeded", False)
                and previous_clipboard == getattr(self, "_pending_injected_text", None)
                and sequence == getattr(self, "_pending_clipboard_sequence", None)
            ):
                previous_clipboard = getattr(self, "_pending_clipboard_restore", None)
            self._last_undo_content = previous_clipboard
        except Exception:
            self._last_undo_content = None
        try:
            if use_paste_shortcut and field_info and not field_info.get("is_secure"):
                from injection.field_reader import text_for_insertion

                if field_info.get("uia_id"):
                    from injection.browser_target import spaced

                    text = spaced(field_info, text)
                else:
                    text = text_for_insertion(field_info, text)
            pyperclip.copy(text)
            self._pending_clipboard_sequence = self._clipboard_sequence()
            if len(text) > _MAX_INJECT_LENGTH:
                return False, "Text too long to paste automatically — copy it from history"
            if not use_paste_shortcut:
                return False, "Copied to clipboard"
            if (field_info or {}).get("is_secure"):
                return False, "Protected field — copied to clipboard"
            if (field_info or {}).get("is_text_field") is False:
                return False, "Select a text field — copied to clipboard"
            if not self._destination_matches(field_info):
                return False, "Destination changed — copied to clipboard"
            proc = (field_info or {}).get("exe_name") or _get_foreground_process_name()
            self.clipboard_restore_delay_ms = (
                5000
                if proc in {"mstsc.exe", "msrdc.exe", "wfica32.exe"}
                else 3000
                if proc in {"winword.exe", "outlook.exe", "olk.exe", "whatsapp.exe"}
                else 800
            )
            browser_field = field_info.get("uia_id")
            if browser_field:
                from injection import browser_target

                before = browser_target.value(field_info)
            # Existing user-held modifiers can turn Ctrl+V into a different command.
            if any(
                ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000
                for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C)
            ):
                return False, "Release shortcut keys — copied to clipboard"
            if not self._destination_matches(field_info):
                return False, "Destination changed — copied to clipboard"
            if (
                self._clipboard_sequence() != self._pending_clipboard_sequence
                or pyperclip.paste() != text
            ):
                return False, "Clipboard changed — copy your words from history"
            kind = (field_info.get("focused_class") or "").lower()
            native = field_info.get("focused_hwnd") and (
                kind == "edit" or kind.startswith("richedit")
            )
            if native:
                from injection.field_reader import caret_position, paste_and_verify

                if not paste_and_verify(field_info["focused_hwnd"], text):
                    logger.warning("insertion_unverified", correlation_id=correlation_id)
                    return False, "Check the editor before pasting again"
                self._edit_caret = caret_position(field_info["focused_hwnd"])
            elif not send_paste_once(ctypes.windll.user32):
                return False, "Paste not confirmed — copied to clipboard"
            verified = native or (
                browser_field and browser_target.confirmed(field_info, before, text)
            )
            succeeded = True
            self.last_delivery_status = "confirmed" if verified else "attempted"
            self._last_injected_text = text
            self._last_injected_field_info = field_info
            self._last_injected_hwnd = field_info["hwnd"]
            self._last_injected_correlation_id = correlation_id
            if verified:
                logger.info("insertion_confirmed", correlation_id=correlation_id, chars=len(text))
                return (
                    True,
                    "Verified in Notepad."
                    if proc.lower() == "notepad.exe"
                    else "Insertion verified.",
                )
            logger.info("paste_sent", correlation_id=correlation_id, chars=len(text))
            return True, "Text sent to the selected application."
        except Exception:
            logger.exception("text_injection_failed", correlation_id=correlation_id)
            return False, "Paste not confirmed — copy your words from history"
        finally:
            self._pending_clipboard_restore = previous_clipboard
            self._pending_injection_succeeded = succeeded
            self._pending_restore_text_len = len(text)
            self._pending_injected_text = text

    def restore_clipboard(self, token: int | None = None) -> None:
        """
        Perform deferred clipboard restore after injection.

        Called after the target's clipboard consumption delay via QTimer.
        Never sleep on the main Qt thread.
        """
        if token is not None and token != getattr(self, "clipboard_restore_token", 0):
            return  # An older timer must not restore a newer dictation's clipboard.
        injected_text = getattr(self, "_pending_injected_text", None)
        clipboard = getattr(self, "_pending_clipboard_restore", None)
        succeeded = getattr(self, "_pending_injection_succeeded", False)
        self._pending_clipboard_restore = None
        self._pending_injection_succeeded = False
        self._pending_restore_text_len = 0

        if clipboard is None:
            return
        # Only restore on success — on failure, text stays in clipboard
        if not succeeded:
            return
        try:
            if injected_text is not None and pyperclip.paste() != injected_text:
                return  # The user copied something else during the consumption delay.
            if self._clipboard_sequence() != getattr(self, "_pending_clipboard_sequence", None):
                return  # A newer copy of even identical text belongs to the user.
            pyperclip.copy(clipboard)
        except Exception:
            pass

    def undo_last_inject(self) -> tuple[bool, str]:
        """
        Undo the last injection by restoring the previous clipboard content.
        Returns (success, message).
        """
        if self._last_undo_content is None:
            return False, "No undo available - nothing was copied before last injection"

        try:
            pyperclip.copy(self._last_undo_content)
            self._last_undo_content = None  # Clear after use
            logger.info("undo_inject_success")
            return True, "Previous clipboard restored. Paste to recover."
        except Exception as e:
            logger.error("undo_inject_failed", error=str(e))
            return False, f"Undo failed: {e}"

    def get_last_injected_text(self) -> str:
        return self._last_injected_text or ""

    def _edit_last(self, replacement, correlation_id):
        from injection.field_reader import caret_position, replace_verified_range

        field = self._last_injected_field_info
        caret = getattr(self, "_edit_caret", None)
        if caret is None or not field or not self._destination_matches(field):
            return False, "Voice editing needs the original verified editor."
        hwnd = field["focused_hwnd"]
        self._edit_caret = None
        if not replace_verified_range(hwnd, caret, self._last_injected_text, replacement):
            return False, "Check the editor. The text or cursor may have changed."
        self._last_injected_text = replacement
        self._last_injected_correlation_id = correlation_id
        if replacement:
            self._edit_caret = caret_position(hwnd)
        return True, "Applied change command" if replacement else "Removed last dictation"

    def scratch_that(self, correlation_id=None):
        return self._edit_last("", correlation_id)

    def replace_last_injected(self, old, new, correlation_id=None):
        current = self._last_injected_text or ""
        if not old.strip() or not current:
            return False, "Nothing to change"
        pattern = re.compile(re.escape(old.strip()), re.IGNORECASE)
        rewritten, count = pattern.subn(lambda _: new.strip(), current, count=1)
        if not count:
            return False, "Could not find those words in the previous dictation"
        return self._edit_last(rewritten, correlation_id)

    def get_undo_available(self) -> bool:
        """Check if undo is available."""
        return self._last_undo_content is not None
