"""Typed Win32 keyboard input; a paste is dispatched once, never replayed."""

import ctypes
from ctypes import wintypes


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("data",)
    _fields_ = [("type", wintypes.DWORD), ("data", _INPUTUNION)]


def _key(vk, flags=0):
    return INPUT(type=1, ki=KEYBDINPUT(wVk=vk, dwFlags=flags))


def send_paste_once(user32):
    """Return whether all four input events were accepted, not target receipt."""
    events = (INPUT * 4)(_key(0x11), _key(0x56), _key(0x56, 2), _key(0x11, 2))
    accepted = 0
    try:
        accepted = user32.SendInput(4, events, ctypes.sizeof(INPUT))
        return accepted == 4
    finally:
        if accepted != 4:
            # Release potentially accepted downs without repeating Ctrl+V.
            releases = (INPUT * 2)(_key(0x56, 2), _key(0x11, 2))
            user32.SendInput(2, releases, ctypes.sizeof(INPUT))


user32 = ctypes.windll.user32
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
kernel32 = ctypes.windll.kernel32
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


def set_taskbar_identity(hwnd: int, icon_path: str) -> None:
    """Associate the frameless Qt window with the app before its first show."""
    import subprocess
    import sys
    from pathlib import Path

    from win32com.propsys import propsys, pscon

    command = [sys.executable]
    frozen = getattr(sys, "frozen", False)
    if not frozen:
        command.append(str(Path(sys.argv[0]).resolve()))
    store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
    # Windows resolves relaunch properties when the ID is applied, so set it last.
    for key, value in (
        (pscon.PKEY_AppUserModel_RelaunchCommand, subprocess.list2cmdline(command)),
        (
            pscon.PKEY_AppUserModel_RelaunchIconResource,
            (sys.executable if frozen else icon_path) + ",0",
        ),
        (pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, "Rota AI"),
        (pscon.PKEY_AppUserModel_ID, "RotaAI.Desktop"),
    ):
        store.SetValue(key, propsys.PROPVARIANTType(value))
