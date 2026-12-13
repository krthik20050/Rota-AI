"""Render the real Qt screens against isolated, synthetic local data."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from data.config import ConfigManager
from data.history import HistoryManager
from data.snippets import SnippetsManager
from ui.main_window import MainWindow
from ui.onboarding import OnboardingDialog
from ui.overlay.pill_overlay import PillOverlay
from ui.overlay.pill_state import PillOutcome, PillState


def render(output: Path):
    output.mkdir(parents=True, exist_ok=True)
    os.environ.pop("GEMINI_API_KEY", None)
    os.environ.pop("GROQ_API_KEY", None)
    app = QApplication.instance() or QApplication([])
    # Offscreen Qt on Windows needs explicit system font loading for glyphs.
    if sys.platform == "win32":
        for filename in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):
            QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{filename}")
    app.setQuitOnLastWindowClosed(False)
    timings = {}
    with tempfile.TemporaryDirectory(prefix="rota-visual-", dir=output.resolve()) as folder:
        config = ConfigManager(config_path=str(Path(folder) / "config.json"))
        config._handle_startup = lambda: None
        config.set("hotkey", "f9")
        config.set("gemini_api_key", "")
        config.set("groq_api_key", "")
        history = HistoryManager(db_path=str(Path(folder) / "history.db"))
        import ui.pages.dictionary_page as dictionary_module

        dictionary_module._DICT_PATH = Path(folder) / "dictionary.json"
        dictionary_module._DICT_PATH.write_text(
            json.dumps({"vocabulary": ["Rota", "OpenTelemetry", "Karthik"]}), encoding="utf-8"
        )
        snippets = SnippetsManager(str(Path(folder) / "snippets.json"))
        start = time.perf_counter()
        window = MainWindow(
            history, lambda: None, lambda: None, config=config, snippets_manager=snippets
        )
        window.show()
        app.processEvents()
        timings["hub_construct_and_show_ms"] = round((time.perf_counter() - start) * 1000, 1)

        def capture(widget, name):
            for _ in range(4):
                app.processEvents()
            widget.grab().save(str(output / f"{name}.png"))

        capture(window, "home-empty")
        recovered = [
            {
                "id": "synthetic-recovery",
                "created": "2026-10-19 10:30:00",
                "text": "Please move our review to Thursday. I will send the updated notes",
                "status": "pending",
            }
        ]
        window.home_page.recovery_panel.set_entries(recovered)
        capture(window, "home-saved-incomplete")
        recovered[0].update(
            status="ready",
            text=(
                "Please move our review to Thursday. I will send the updated notes before lunch."
            ),
        )
        window.home_page.recovery_panel.set_entries(recovered)
        capture(window, "home-saved-ready")
        window.resize(860, 600)
        capture(window, "home-saved-small")
        window.home_page.recovery_panel.set_entries([])
        window.resize(1100, 760)
        for text in [
            "Let's move the review to Thursday. I'll send the updated notes before lunch.",
            "The next release should make it easier to speak, edit, and get back to work.",
            "Remember to check the microphone before the meeting.",
        ]:
            history.add_entry(text, text, False)
        window.refresh_history()
        for name in window.page_indexes:
            window._select_page(name)
            capture(window, name)
        window._select_page("settings")
        for index in range(window.settings_page._category_tabs.count()):
            window.settings_page._category_tabs.setCurrentIndex(index)
            capture(window, f"settings-{index}")
        window._select_page("history")
        window.history_page.search.setText("missing-query")
        capture(window, "history-no-match")
        window.history_page.search.clear()
        window._select_page("home")
        window.set_error_details(
            "Microphone unavailable. Choose a working input in Settings, then try again."
        )
        capture(window, "home-recovery")
        window.set_error_details("")
        window.resize(860, 600)
        window._select_page("home")
        capture(window, "home-small")
        window.resize(1280, 860)
        capture(window, "home-large")
        onboarding = OnboardingDialog(config=config)
        onboarding.show()
        for index in range(onboarding._TOTAL_STEPS):
            onboarding._show_step(index)
            capture(onboarding, f"onboarding-{index}")
        pill = PillOverlay()
        # Rendering must not play sounds or touch the user's audio output.
        import ui.overlay.pill_overlay as overlay_module

        overlay_module.play_haptic = lambda *_: None
        if hasattr(pill, "set_reduced_motion"):
            pill.set_reduced_motion(True)
        for state in PillState:
            pill.set_state(state)
            pill.show_overlay()
            if hasattr(pill, "_text_opacity"):
                pill._text_opacity = 1.0
            capture(pill, f"bar-{state.name.lower()}")
        for outcome in PillOutcome:
            pill.show_outcome(outcome)
            pill._text_opacity = 1.0
            capture(pill, f"bar-outcome-{outcome.value}")
        for widget in (pill, onboarding, window):
            widget.hide()
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        history._conn.close()
    (output / "measurements.json").write_text(json.dumps(timings, indent=2))
    print(json.dumps(timings))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    render(parser.parse_args().output)
