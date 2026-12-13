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
        browser = (field_info or {}).get("exe_name", "").lower() in {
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
            if not original or focused == original:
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
            native = (
                proc.lower() == "notepad.exe"
                and field_info.get("focused_hwnd")
                and (kind == "edit" or kind.startswith("richedit"))
            )
            if native:
                from injection.field_reader import paste_and_verify

                if not paste_and_verify(field_info["focused_hwnd"], text):
                    logger.warning("insertion_unverified", correlation_id=correlation_id)
                    return False, "Check Notepad before pasting again"
            elif not send_paste_once(ctypes.windll.user32):
                return False, "Paste not confirmed — copied to clipboard"
            succeeded = True
            self.last_delivery_status = "confirmed" if native else "attempted"
            self._last_injected_text = text
            self._last_injected_field_info = field_info
            self._last_injected_hwnd = field_info["hwnd"]
            self._last_injected_correlation_id = correlation_id
            if native:
                logger.info("insertion_confirmed", correlation_id=correlation_id, chars=len(text))
                return True, "Verified in Notepad."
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

    def _send_backspaces(self, count: int) -> tuple[bool, str]:
        if count <= 0:
            return False, "Nothing to delete"
        if count > 2000:
            return False, "Refusing to delete too much text at once"
        try:
            # Send Backspace events using native Windows keybd_event.
            # WHY: Lightweight, synchronous keystroke simulation with zero hook conflicts.
            VK_BACK = 0x08
            KEYEVENTF_KEYUP = 0x0002
            for _ in range(count):
                ctypes.windll.user32.keybd_event(VK_BACK, 0, 0, 0)
                time.sleep(0.002)
                ctypes.windll.user32.keybd_event(VK_BACK, 0, KEYEVENTF_KEYUP, 0)
                time.sleep(0.005)  # 5ms delay between backspaces for reliability
            return True, f"Deleted {count} characters"
        except Exception as e:
            logger.error("backspace_injection_failed", error=str(e))
            return False, f"Delete failed: {e}"

    def scratch_that(self, correlation_id: str | None = None) -> tuple[bool, str]:
        """Delete the last injected text by sending backspace N times."""
        text = (self._last_injected_text or "").strip()
        if not text:
            return False, "No previous injection to scratch"
        if correlation_id is not None and self._last_injected_correlation_id != correlation_id:
            return False, "Scratch that is only allowed for the active recording session"

        try:
            current_hwnd = ctypes.windll.user32.GetForegroundWindow()
        except Exception:
            current_hwnd = None
        if self._last_injected_hwnd is not None and current_hwnd != self._last_injected_hwnd:
            return False, "Scratch that is only allowed in the original target window"

        ok, msg = self._send_backspaces(len(text))
        if ok:
            self._last_injected_text = None
            self._last_injected_hwnd = None
            self._last_injected_correlation_id = None
        return ok, msg

    def replace_last_injected(
        self, old: str, new: str, correlation_id: str | None = None
    ) -> tuple[bool, str]:
        """
        Apply voice edit command: change X to Y on the last injected text.
        Replaces first case-insensitive match, rewrites text in-place.
        """
        current = (self._last_injected_text or "").strip()
        if not current:
            return False, "No previous injection to edit"
        if not old.strip():
            return False, "Missing source text for change command"
        if correlation_id is not None and self._last_injected_correlation_id != correlation_id:
            return False, "Edit is only allowed for the active recording session"

        pattern = re.compile(re.escape(old.strip()), re.IGNORECASE)
        if not pattern.search(current):
            return False, f"Could not find '{old}' in last text"

        rewritten = pattern.sub(new.strip(), current, count=1)

        # SECURITY: only perform destructive replace if we can restore focus
        # to the same window the last injection targeted. This prevents
        # cross-window data loss when focus has moved.
        last_hwnd = self._last_injected_hwnd
        last_field = self._last_injected_field_info

        if last_hwnd is None:
            return False, "No reliable context for edit — please edit manually"

        original = current
        try:
            # Attempt to restore focus to the original field if we have info.
            restored = True
            if last_field:
                try:
                    from injection.field_detector import restore_focus_and_click

                    restored = restore_focus_and_click(last_field)
                except Exception:
                    restored = False

            try:
                current_hwnd = ctypes.windll.user32.GetForegroundWindow()
            except Exception:
                current_hwnd = None

            if not restored or current_hwnd != last_hwnd:
                return False, "Could not restore focus to original target — manual edit required"

            ok, msg = self._send_backspaces(len(current))
            if not ok:
                return False, msg

            try:
                current_hwnd = ctypes.windll.user32.GetForegroundWindow()
            except Exception:
                current_hwnd = None
            if current_hwnd != last_hwnd:
                return False, "Target window changed during edit — manual edit required"

            inject_ok, inject_msg = self.inject(
                rewritten, correlation_id=correlation_id, field_info=last_field
            )
            if not inject_ok:
                try:
                    pyperclip.copy(original)
                    self.inject(original, correlation_id=None, field_info=last_field)
                except Exception:
                    pass
                return False, inject_msg

            return True, "Applied change command"
        except Exception as exc:
            logger.exception("replace_last_injected_failed")
            return False, f"Edit failed: {exc}"

    def get_undo_available(self) -> bool:
        """Check if undo is available."""
        return self._last_undo_content is not None
