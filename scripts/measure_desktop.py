"""Measure source setup startup and idle, without using personal data or models."""

import json
import os
import sys
import time
from pathlib import Path

started = time.perf_counter()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import psutil  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402

from app.controller import RotaApp  # noqa: E402

rota = RotaApp()
process = psutil.Process()
result = {
    "scope": "offscreen source, first-run setup, no speech model loaded",
    "startup_to_constructed_ms": round((time.perf_counter() - started) * 1000, 1),
}


def begin():
    process.cpu_percent()
    result["rss_mib"] = round(process.memory_info().rss / 1024**2, 1)
    QTimer.singleShot(3000, finish)


def finish():
    result["idle_cpu_percent_three_seconds"] = process.cpu_percent()
    result["source_smoke_exit"] = 0
    Path(os.environ["ROTA_MEASURE_OUTPUT"]).write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result))
    rota.exit_app()


QTimer.singleShot(500, begin)
raise SystemExit(rota.app.exec())
