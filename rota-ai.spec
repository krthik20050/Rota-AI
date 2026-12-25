# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Rota AI
# Build: pyinstaller rota-ai.spec

import os
import sys
from PyInstaller.utils.hooks import collect_data_files
import re
from pathlib import Path

# Fail before packaging if the build environment lacks the actual UI binding.
from PySide6 import QtCore, QtGui, QtMultimedia, QtWidgets

ROOT = Path(SPECPATH)
DESKTOP = ROOT / "desktop"
VERSION_FILE = DESKTOP / "app" / "version.py"
IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

APP_VERSION = "1.0.0"
if VERSION_FILE.exists():
    match = re.search(
        r'__version__\s*=\s*["\']([^"\']+)["\']',
        VERSION_FILE.read_text(encoding="utf-8"),
    )
    if match:
        APP_VERSION = match.group(1)

common_hiddenimports = [
    # PySide6 essentials
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtMultimedia",
    # sounddevice
    "sounddevice",
    "_sounddevice_data",
    "faster_whisper.vad",
    # faster-whisper / ctranslate2
    "faster_whisper",
    "ctranslate2",
    # audio / misc
    "pydub",
    "pyperclip",
    "pyautogui",
    "structlog",
    "noisereduce",
    "dotenv",
    "groq",
    "httpx",
    "psutil",
    # Dynamic platform factory imports
    "plat",
]

platform_hiddenimports = []
if IS_WINDOWS:
    import comtypes.client
    comtypes.client.GetModule("UIAutomationCore.dll")
    platform_hiddenimports = [
        "comtypes.gen.UIAutomationClient",
        # pynput / keyboard system hooks
        "pynput.keyboard._win32",
        "pynput.mouse._win32",
        "pynput._util.win32",
        "keyboard",
        # pywin32
        "win32com.propsys.propsys",
        "win32com.propsys.pscon",
        "win32api",
        "win32con",
        "win32gui",
        "win32process",
        "pywintypes",
    ]
elif IS_MACOS:
    platform_hiddenimports = [
        "pynput.keyboard._darwin",
        "pynput.mouse._darwin",
        "pynput._util.darwin",
        "AppKit",
        "ApplicationServices",
        "Quartz",
        "objc",
        "keyring",
        "plat.macos_hotkey",
        "plat.macos_injector",
        "plat.macos_instance_guard",
        "plat.macos_setup",
        "plat.macos_startup",
        "plat.macos_window",
    ]
elif IS_LINUX:
    platform_hiddenimports = [
        "evdev",
        "keyring",
        "Xlib",
        "plat.linux_hotkey",
        "plat.linux_injector",
        "plat.linux_secrets",
        "plat.linux_startup",
        "plat.linux_window",
    ]

speech_data = collect_data_files("faster_whisper", includes=["assets/*.onnx"])
for variable, model in [("ROTA_BASE_EN_DIR", "base.en"), ("ROTA_BASE_DIR", "base")]:
    if not IS_WINDOWS or not os.environ.get(variable):
        continue
    weights = Path(os.environ[variable])
    for name in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt"):
        speech_data.append((str(weights / name), f"models/{model}"))

block_cipher = None

a = Analysis(
    [str(ROOT / "desktop" / "app" / "main.py")],
    pathex=[str(DESKTOP)],
    binaries=[],
    datas=speech_data + [
        # Desktop sub-packages
        (str(DESKTOP / "ai"),        "ai"),
        (str(DESKTOP / "audio"),     "audio"),
        (str(DESKTOP / "data"),      "data"),
        (str(DESKTOP / "injection"), "injection"),
        (str(DESKTOP / "plat"),      "plat"),
        (str(DESKTOP / "services"),  "services"),
        (str(DESKTOP / "ui"),        "ui"),
        (str(DESKTOP / "utils"),     "utils"),
        (str(DESKTOP / "assets"),    "assets"),
        # .env template (user fills in API keys)
        (str(ROOT / ".env.example") if (ROOT / ".env.example").exists() else str(ROOT / "requirements.txt"), "."),
    ],
    hiddenimports=common_hiddenimports + platform_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Never collect a second Qt binding from a developer environment.
        "PyQt6",
        "PyQt5",
        "PySide2",
        # Silero runs through faster-whisper's ONNX runtime.
        "torch",
        "torchaudio",
        "silero_vad",
        # Dev / test only
        "pytest",
        "IPython",
        "notebook",
        "matplotlib",
        # Large unused stdlib
        "tkinter",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

if IS_WINDOWS:
    # Qt uses the Windows ICU API. An unrelated ICU DLL on PATH can have
    # incompatible exports and prevent QtCore from loading in the bundle.
    a.binaries = [entry for entry in a.binaries if entry[0].lower() != "icuuc.dll"]

# Source directories can contain generated local data after development/tests.
# Never distribute a developer database or stale Python bytecode as app data.
a.datas = [
    entry for entry in a.datas
    if "__pycache__" not in Path(entry[0]).parts
    and not entry[0].lower().endswith((".pyc", ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3"))
]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RotaAI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # no console window for end users
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(DESKTOP / "assets" / "icon.ico") if IS_WINDOWS else None,
    version_file=None,
    uac_admin=False,        # don't force UAC — most features work without admin
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="RotaAI",
)

if IS_MACOS:
    app = BUNDLE(
        coll,
        name="RotaAI.app",
        icon=str(DESKTOP / "assets" / "icon.icns")
        if (DESKTOP / "assets" / "icon.icns").exists()
        else None,
        bundle_identifier="com.rotaai.app",
        info_plist={
            "CFBundleName": "Rota AI",
            "CFBundleDisplayName": "Rota AI",
            "CFBundleShortVersionString": APP_VERSION,
            "CFBundleVersion": APP_VERSION,
            "NSMicrophoneUsageDescription": "Rota AI records microphone audio for dictation.",
            "NSAppleEventsUsageDescription": "Rota AI uses Apple Events to paste dictated text into the active app.",
            "NSHumanReadableCopyright": "Copyright Rota AI contributors",
            "LSMinimumSystemVersion": "13.0",
        },
    )
