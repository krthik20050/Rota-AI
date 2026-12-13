from __future__ import annotations

from enum import Enum

from PySide6.QtCore import QObject, Signal


class HotkeySignalBridge(QObject):
    start_requested = Signal()
    stop_requested = Signal()
    cancel_requested = Signal()
    health_report = Signal(object)
    ui_callback = Signal(object)


class DebugLogBridge(QObject):
    line_received = Signal(str)


class RecordingState(Enum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    INJECTING = "INJECTING"
    DONE = "DONE"
    ERROR = "ERROR"
