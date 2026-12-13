"""Opt-in interactive delivery lab. Use only fresh local synthetic test documents.

An operator selects windows using native UI tools. This script invokes the real
capture/inject/restore implementation and writes bounded result metadata. It
does not select, activate, click, read document text, or submit to a target app.
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))

from PySide6.QtCore import QMimeData
from PySide6.QtWidgets import QApplication

from injection.field_detector import get_focused_field_info
from injection.injector import TextInjector


def run(folder):
    folder.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    original = QMimeData()
    clipboard = app.clipboard()
    for fmt in clipboard.mimeData().formats():
        original.setData(fmt, clipboard.mimeData().data(fmt))
    injector = TextInjector()
    captured = None
    seen = None
    restore_at = None
    (folder / "ready.json").write_text('{"ready":true}', encoding="utf-8")
    try:
        while True:
            app.processEvents()
            if restore_at is not None and time.monotonic() >= restore_at:
                injector.restore_clipboard(injector.clipboard_restore_token)
                restore_at = None
            path = folder / "request.json"
            if path.exists():
                request = json.loads(path.read_text(encoding="utf-8-sig"))
                if request["id"] != seen:
                    seen = request["id"]
                    operation = request["operation"]
                    response = {"id": seen, "operation": operation}
                    if operation == "stop":
                        return
                    if operation == "capture":
                        captured = get_focused_field_info()
                        response.update(
                            {
                                key: captured.get(key)
                                for key in (
                                    "hwnd",
                                    "pid",
                                    "focused_hwnd",
                                    "focused_class",
                                    "is_text_field",
                                    "is_secure",
                                )
                            }
                        )
                    elif operation == "paste":
                        text = request["text"]
                        ok, message = injector.inject(text, field_info=captured)
                        response.update(
                            ok=ok,
                            message=message,
                            status=injector.last_delivery_status,
                            characters=len(text),
                        )
                        if ok:
                            restore_at = (
                                time.monotonic() + injector.clipboard_restore_delay_ms / 1000
                            )
                    else:
                        raise ValueError("Unknown lab operation")
                    (folder / "result.json").write_text(json.dumps(response), encoding="utf-8")
            time.sleep(0.05)
    finally:
        clipboard.setMimeData(original)
        app.processEvents()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder)
