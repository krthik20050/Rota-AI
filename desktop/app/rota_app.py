from __future__ import annotations

import logging
import os
import socket
import sys
import threading
from collections.abc import Callable
from datetime import datetime

import structlog
from PySide6.QtCore import QObject, QSocketNotifier, Qt, QTimer, Slot
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ai.auto_improvement import AutoImprovementSystem
from app.health_check import HealthCheckReport, StartupHealthChecker
from app.hotkey_mixin import HotkeyMixin
from app.instance_guard import release_instance_mutex
from app.logging_config import log_event
from app.processing_pipeline_mixin import ProcessingPipelineMixin
from app.recording_state_mixin import RecordingStateMixin
from app.recovery_mixin import RecoveryMixin
from app.service_wiring import build_app_services
from app.signal_bridges import HotkeySignalBridge, RecordingState

# Mixins — each handles a coherent subsystem
from app.thread_lifecycle_mixin import ThreadLifecycleMixin
from app.transcriber_mixin import TranscriberMixin
from data.snippets import SnippetsManager
from plat import get_hotkey_handler as _get_hotkey_handler
from services.inference_process import InferenceProcess
from telemetry.latency_tracker import LatencyTracker
from ui.debug_window import DebugWindow
from ui.main_window import MainWindow
from ui.overlay.pill_overlay import PillOverlay
from ui.toast import Toast
from ui.tray import RotaTrayIcon
from utils.error_reporter import build_error_body, open_github_report

logger = structlog.get_logger(__name__)

# ── Crash detection flag ─────────────────────────────────────────────────
# Written on graceful exit, checked on startup. If the file still exists
# at startup, the previous session crashed or was killed.
_CRASH_FLAG_FILENAME = ".last_run_crashed"


def _crash_flag_path() -> str:
    """Store the crash flag in the platform-specific app data directory."""
    if sys.platform == "darwin":
        _dir = os.path.join(os.path.expanduser("~/Library/Application Support"), "RotaAI")
    elif sys.platform.startswith("linux"):
        _xdg_state = os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state"))
        _dir = os.path.join(_xdg_state, "rota-ai")
    else:
        _dir = os.path.join(os.environ.get("APPDATA", "."), "RotaAI")
    os.makedirs(_dir, exist_ok=True)
    return os.path.join(_dir, _CRASH_FLAG_FILENAME)


def _write_crash_flag():
    """Write a flag file that proves the session started."""
    try:
        path = _crash_flag_path()
        with open(path, "w") as f:
            f.write(f"crashed_at={datetime.now().isoformat()}\n")
    except Exception:
        pass


def _clear_crash_flag():
    """Remove the crash flag — called only on graceful shutdown."""
    try:
        path = _crash_flag_path()
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def _check_crash_flag() -> str:
    """Return the contents of the crash flag if it exists, else empty string."""
    try:
        path = _crash_flag_path()
        if os.path.exists(path):
            with open(path) as f:
                return f.read().strip()
    except Exception:
        pass
    return ""


class RotaApp(
    RecoveryMixin,
    ThreadLifecycleMixin,
    RecordingStateMixin,
    TranscriberMixin,
    ProcessingPipelineMixin,
    HotkeyMixin,
    QObject,
):
    """Main application controller. Coordinates all subsystems via mixins."""

    def __init__(self, instance_listen_sock: socket.socket | None = None):
        if sys.platform == "win32":
            import ctypes

            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RotaAI.Desktop")
            except OSError:
                logger.warning("app_identity_unavailable")
        self.app = QApplication(sys.argv)
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self._icon_path = os.path.join(root, "assets", "icon.ico")
        self.app.setWindowIcon(QIcon(self._icon_path))
        super().__init__()
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setApplicationName("Rota")
        logger.info("app_start")

        self._instance_listen_sock = instance_listen_sock
        self._instance_wake_notifier = None
        if instance_listen_sock is not None:
            self._instance_wake_notifier = QSocketNotifier(
                instance_listen_sock.fileno(),
                QSocketNotifier.Type.Read,
                self,
            )
            self._instance_wake_notifier.activated.connect(self._on_instance_wake_ready)

        services = build_app_services()
        self.config = services.config
        self.history = services.history
        self.session_store = services.session_store
        self.insights_service = services.insights_service
        self.enhanced_insights = services.enhanced_insights
        self.recorder = services.recorder
        self.transcriber = None
        self.ai_processor = services.ai_processor
        self.injector = services.injector
        self.snippets = SnippetsManager()
        self.auto_improvement = AutoImprovementSystem(
            personal_dict=self.ai_processor.personal_dict if self.ai_processor else None,
            style_profile=self.ai_processor._get_style_profile() if self.ai_processor else None,
        )

        # Latency tracker for debug dashboard (rolling average of last 50 sessions)
        self.latency_tracker = LatencyTracker(window_size=50)
        from audio.audio_control import SystemAudioController

        self.audio_controller = SystemAudioController(self.config)

        self.state = RecordingState.IDLE
        self._start_time = 0
        from audio.languages import compatible_model

        self._current_model_size = compatible_model(
            str(self.config.get("model_size") or "base"), self.config.get("speech_language", "en")
        )
        self._current_cpu_threads = int(self.config.get("cpu_threads", 0))
        self._state_lock = threading.RLock()
        self._hotkey_last_trigger_at = 0.0
        self._hotkey_debounce_seconds = 0.2
        self._hotkey_restart_attempted = False
        self._processing_session_id = None
        self._processor_thread = None
        self._exit_pending = False
        self._inference_process = InferenceProcess() if sys.platform == "win32" else None
        self._retired_processor_threads = []
        self._processor_thread_lock = threading.Lock()
        self._duration_timer = QTimer()
        self._duration_timer.timeout.connect(self._check_max_duration)
        self._processing_timeout_timer = QTimer(self)
        self._processing_timeout_timer.setSingleShot(True)
        self._processing_timeout_timer.timeout.connect(self._on_processing_timeout)
        self._active_toast = None
        self._active_session = None
        self._sessions = {}
        self._transcriber_thread = None
        self._retired_transcriber_threads = []
        self._transcriber_loading = False
        self._transcriber_error = None
        self._transcriber_state_lock = threading.Lock()
        self._health_report = None
        self._recording_enabled = True
        self._metrics_timer = QTimer()
        self._metrics_timer.timeout.connect(self._update_metrics)
        self._metrics_timer.start(1000)

        self._last_session_id = None
        self._latest_raw_text = ""
        self._latest_cleaned_text = ""
        self._latest_timings = {}
        self._last_recording_seconds = 0.0

        self.overlay = PillOverlay()
        self.recorder.audio_level_signal.connect(self.overlay.on_audio_level)
        self.recorder.input_device = self.config.get("microphone_device", "") or None
        self.overlay.stop_requested.connect(self._handle_hotkey_stop)
        self.overlay.cancel_requested.connect(self._cancel_recording)
        self.overlay.start_requested.connect(self._handle_hotkey_start)
        self.overlay.recovery_requested.connect(self._recover_from_bar)
        scope = self.config.get("ui_font_scope", "app")
        self.overlay.set_text_font(
            self.config.get("ui_font_family", "Segoe UI")
            if scope in ("app", "overlay")
            else "Segoe UI",
            self.config.get("ui_font_size", 14) if scope in ("app", "overlay") else 14,
        )
        self.overlay.set_reduced_motion(bool(self.config.get("reduced_motion", False)))
        self.overlay.set_idle_visible(bool(self.config.get("show_rota_bar", False)))

        self.hotkey_bridge = HotkeySignalBridge()
        self.hotkey_bridge.start_requested.connect(self._handle_hotkey_start)
        self.hotkey_bridge.stop_requested.connect(self._handle_hotkey_stop)
        self.hotkey_bridge.cancel_requested.connect(self._cancel_recording)
        self.hotkey_bridge.health_report.connect(self._on_health_report)
        self.hotkey_bridge.ui_callback.connect(self._run_ui_callback)

        self.main_window = MainWindow(
            self.history,
            self._handle_manual_start,
            self._handle_manual_stop,
            self.show_settings,
            snippets_manager=self.snippets,
            personal_dict=self.ai_processor.personal_dict if self.ai_processor else None,
            ai_processor=self.ai_processor if self.config.get("ai_enabled") else None,
            config=self.config,
        )
        self.recorder.audio_level_signal.connect(self.main_window.home_page.on_audio_level)
        self.main_window.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        if sys.platform == "win32":
            from injection.windows_input import set_taskbar_identity

            try:
                set_taskbar_identity(int(self.main_window.winId()), self._icon_path)
            except Exception:
                logger.warning("taskbar_identity_unavailable", exc_info=True)
        self.main_window.settings_page.setup_requested.connect(self._show_audio_setup)
        self._setup_recovery()

        self._onboarding_pending = not self.config.get("onboarding_complete", False)

        # macOS: show dependency/permission setup wizard before anything else
        self._macos_setup_pending = False
        if sys.platform == "darwin":
            from plat.macos_setup import is_setup_done

            self._macos_setup_pending = not is_setup_done()

        if self._macos_setup_pending:
            self._show_macos_setup()
        elif self._onboarding_pending:
            self._show_onboarding()
        else:
            self.main_window.show()

        log_event("main_window_created", visible=self.main_window.isVisible())
        QTimer.singleShot(0, self._log_window_visible)
        if not self._onboarding_pending and not self._macos_setup_pending:
            QTimer.singleShot(0, self._deferred_startup)

        # ── Crash detection ─────────────────────────────────────────────
        crashed_data = _check_crash_flag()
        if crashed_data:
            logger.warning("previous_run_crashed", data=crashed_data)
            # On next deferred startup, show a toast about the previous crash
            self._previous_run_crashed = True
            self._crash_flag_data = crashed_data
        else:
            self._previous_run_crashed = False
            self._crash_flag_data = ""
        # Write the flag NOW — if we crash before exit, it stays on disk
        _write_crash_flag()

        self.tray = self._create_tray()
        self._setup_tray_connections()
        self.hotkey_handler = None
        self._pipeline_runner: Callable[[str], None] | None = None
        self._backup_manager = None
        # Wire latency tracker into pipeline mixin (unconditional)
        self._latency_tracker = self.latency_tracker

        # Debug dashboard window — shows live state, timings, and rolling latency
        self.debug_window = DebugWindow(
            on_start_clicked=self._handle_manual_start,
            on_stop_clicked=self._handle_manual_stop,
        )
        from PySide6.QtGui import QKeySequence, QShortcut

        self._debug_shortcut = QShortcut(QKeySequence("F12"), self.main_window)
        self._debug_shortcut.activated.connect(self.debug_window.show)

        self._refresh_debug_window()

    def _show_macos_setup(self):
        from ui.macos_first_run import MacOSSetupWizard

        self._macos_setup_dlg = MacOSSetupWizard(parent=None)
        self._macos_setup_dlg.setup_done.connect(self._on_macos_setup_done)
        screen = self.app.primaryScreen().availableGeometry()
        self._macos_setup_dlg.move(
            screen.center().x() - self._macos_setup_dlg.width() // 2,
            screen.center().y() - self._macos_setup_dlg.height() // 2,
        )
        self._macos_setup_dlg.show()

    def _on_macos_setup_done(self):
        self._macos_setup_dlg = None
        self._macos_setup_pending = False
        if self._onboarding_pending:
            QTimer.singleShot(50, self._show_onboarding)
        else:
            self.main_window.show()
            QTimer.singleShot(100, self._deferred_startup)

    def _show_onboarding(self):
        from ui.onboarding import OnboardingDialog

        self._onboarding_dlg = OnboardingDialog(config=self.config, parent=None)
        self._onboarding_dlg.practice_ready.connect(self._prepare_practice_settings)
        self._onboarding_dlg.practice_requested.connect(self._start_practice)
        self._onboarding_dlg.practice_cancelled.connect(self._cancel_recording)
        self._onboarding_dlg.finished_signal.connect(self._on_onboarding_done)
        self._onboarding_dlg.rejected.connect(self._on_onboarding_done)
        screen = self.app.primaryScreen().availableGeometry()
        self._onboarding_dlg.move(
            screen.center().x() - self._onboarding_dlg.width() // 2,
            screen.center().y() - self._onboarding_dlg.height() // 2,
        )
        self._onboarding_dlg.show()
        if self._onboarding_dlg._step == self._onboarding_dlg._PRACTICE:
            self._prepare_practice_settings()

    def _show_audio_setup(self):
        existing = getattr(self, "_onboarding_dlg", None)
        if existing is not None and existing.isVisible():
            existing.raise_()
            return
        self._show_onboarding()
        self._onboarding_dlg._show_step(self._onboarding_dlg._AUDIO)

    def _prepare_practice_settings(self):
        from audio.languages import compatible_model

        if getattr(self, "_runtime_started", False):
            self._apply_settings()
            return
        self._current_model_size = compatible_model(
            self.config.get("model_size", "base.en"), self.config.get("speech_language", "en")
        )
        self._deferred_startup()

    def _on_onboarding_done(self):
        from app.service_wiring import _inject_api_keys

        _inject_api_keys(self.config)
        if self.ai_processor is not None:
            self.ai_processor.update_api_keys(
                groq_key=os.environ.get("GROQ_API_KEY", ""),
                gemini_key=os.environ.get("GEMINI_API_KEY", ""),
            )
        self._onboarding_dlg = None
        self._onboarding_pending = False
        if getattr(self, "_runtime_started", False):
            self._apply_settings()
        QTimer.singleShot(50, self._show_main_after_onboarding)

    def _show_main_after_onboarding(self):
        self.main_window.show()
        if not getattr(self, "_runtime_started", False):
            QTimer.singleShot(100, self._prepare_practice_settings)

    def _create_tray(self):
        tray = RotaTrayIcon(icon_path=self._icon_path)
        tray.report_action.triggered.connect(self._report_bug_from_tray)
        tray.history_action.triggered.connect(self.show_history)
        tray.copy_latest_action.triggered.connect(self._copy_last_dictation)
        tray.dictate_action.triggered.connect(self._tray_dictate)
        tray.open_action.setVisible(True)
        tray.settings_action.setVisible(True)
        tray.mode_action.setVisible(True)
        tray.ai_action.setVisible(True)
        tray.show()
        return tray

    def _copy_last_dictation(self):
        text = (
            getattr(self, "_latest_delivery_text", "")
            or self._latest_cleaned_text
            or self._latest_raw_text
        )
        if not text:
            entries = self.history.get_entries()
            text = (entries[0][3] or entries[0][2]) if entries else ""
        if not text:
            self.show_toast("No dictation to copy yet")
            return
        text = text.replace(SnippetsManager.cursor_marker(), "")
        # Invalidate pending restore even if the recovery text equals its payload.
        token = getattr(self.injector, "clipboard_restore_token", None)
        if isinstance(token, int):
            self.injector.clipboard_restore_token += 1
        QApplication.clipboard().setText(text)
        self.show_toast("Copied. Paste into your text field.")

    def _recover_from_bar(self):
        from ui.overlay.pill_state import PillOutcome

        if self.overlay.get_outcome() == PillOutcome.INSERTION_FAILURE:
            self._copy_last_dictation()
        else:
            self.show_main_window()

    def _deferred_startup(self):
        if getattr(self, "_runtime_started", False):
            return
        self._runtime_started = True
        logger.info("deferred_startup_begin")
        hotkey = str(self.config.get("hotkey") or "f9")
        mode = str(self.config.get("hotkey_mode") or "toggle")
        HotkeyHandler = _get_hotkey_handler()
        self.hotkey_handler = HotkeyHandler(
            hotkey=hotkey,
            mode=mode,
            start_callback=self.hotkey_bridge.start_requested.emit,
            stop_callback=self.hotkey_bridge.stop_requested.emit,
            cancel_callback=self.hotkey_bridge.cancel_requested.emit,
        )
        hotkey_ok = self._start_hotkey_listener()
        self._load_transcriber_async(self._current_model_size)
        self._run_startup_health_checks(hotkey_ok)
        if self.config.get("show_rota_bar", False):
            self.overlay.show_overlay()

        # History display range is a reversible filter, never a retention policy.
        # Production startup must not seed synthetic analytics.

        # Register undo hotkey via the existing pynput listener — do NOT use the
        # `keyboard` library here. That library starts its own WH_KEYBOARD_LL hook
        # thread which conflicts with pynput's thread and causes 0x8001010d /
        # access-violation crashes on Windows.
        try:
            if self.hotkey_handler is not None and self.hotkey_handler.backend == "pynput":
                self.hotkey_handler.add_hotkey(
                    "ctrl+shift+z",
                    lambda: self.hotkey_bridge.ui_callback.emit(self._do_undo_injection),
                )
                logger.info("undo_hotkey_registered")
            else:
                logger.warning(
                    "undo_hotkey_skipped backend=%s", getattr(self.hotkey_handler, "backend", None)
                )
        except Exception as e:
            logger.warning("undo_hotkey_register_failed", error=str(e))
        # Notify about previous crash
        if getattr(self, "_previous_run_crashed", False):
            logger.warning("showing_crash_notification", data=self._crash_flag_data)
            self.show_toast(
                "Rota closed unexpectedly last time. If this keeps happening, open Settings and report the issue.",
                warning=True,
            )
            self._previous_run_crashed = False

        logger.info("deferred_startup_done")
        self._start_auto_backup()
        self._schedule_update_check()

    def _start_auto_backup(self):
        """Start the auto-backup daemon thread."""
        try:
            from services.backup import AutoBackupManager

            enabled = self.config.get("auto_backup_enabled", True)
            self._backup_manager = AutoBackupManager(enabled=enabled)
            self._backup_manager.start()
        except Exception:
            logger.warning("auto_backup_start_failed", exc_info=True)
            self._backup_manager = None

    def _run_startup_health_checks(self, hotkey_ok):
        if sys.platform == "win32":
            appdata_dir = os.path.join(os.environ.get("APPDATA", "."), "RotaAI")
        elif sys.platform == "darwin":
            appdata_dir = os.path.join(
                os.path.expanduser("~/Library/Application Support"), "RotaAI"
            )
        else:
            xdg_data = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
            appdata_dir = os.path.join(xdg_data, "rota-ai")
        checker = StartupHealthChecker(
            appdata_dir=appdata_dir,
            model_size=str(self._current_model_size),
            hotkey_validator=lambda: (
                hotkey_ok,
                "Hotkey listener registered" if hotkey_ok else "F9 hotkey failed to register",
            ),
        )
        checker.run_async(self.hotkey_bridge.health_report.emit)

    def _on_health_report(self, report: HealthCheckReport):
        self._health_report = report
        critical = report.has_critical_failure()
        degraded = report.is_degraded()
        issues = report.failed_messages()
        log_event(
            "startup_health_check",
            status="failed" if critical else ("degraded" if degraded else "ok"),
            checks=[item.__dict__ for item in report.checks],
        )
        self.main_window.update_health_status(
            "critical" if critical else ("degraded" if degraded else "ok"), issues
        )
        if critical:
            self._recording_enabled = False
            self.main_window.set_recording_enabled(False, "F9 disabled: startup checks failed")
            self.main_window.update_hotkey_status("F9 disabled — startup checks failed")
            if issues:
                self.show_toast(
                    f"Startup issue: {issues[0]} — see the status panel for details",
                    warning=True,
                )

    def _log_window_visible(self):
        logger.info(
            "main_window_shown",
            visible=self.main_window.isVisible(),
            active=self.main_window.isActiveWindow(),
            win_id=int(self.main_window.winId()),
        )

    @Slot()
    def _handle_manual_start(self):
        self._dictation_target = self.main_window.home_page.practice_field
        self._dispatch_pipeline_action("start")
        if self._active_session:
            self._hub_session_id = self._active_session.id
        self._dictation_target = None

    @Slot(object)
    def _run_ui_callback(self, callback):
        callback()

    def _start_practice(self):
        dialog = getattr(self, "_onboarding_dlg", None)
        if dialog is None:
            return
        if self.transcriber is None:
            if not self._transcriber_loading:
                self._load_transcriber_async(self._current_model_size)
            dialog.receive_practice_error("Loading the speech model. Try again when it's ready.")
            return
        if self.state == RecordingState.LISTENING:
            self._handle_manual_stop()
        elif self.state == RecordingState.IDLE:
            self._dictation_target = dialog._practice_input
            self._dispatch_pipeline_action("start")
            self._dictation_target = None
            if self._active_session:
                self._practice_session_id = self._active_session.id
                dialog.set_practice_status("Listening. Speak a sentence, then finish dictation.")

    @Slot()
    def _handle_manual_stop(self):
        self._dispatch_pipeline_action("stop")

    def _tray_dictate(self):
        if self.state == RecordingState.LISTENING:
            self._handle_hotkey_stop()
        else:
            self._handle_hotkey_start()

    def set_pipeline_runner(self, runner: Callable[[str], None]) -> None:
        self._pipeline_runner = runner

    def _dispatch_pipeline_action(self, action: str) -> None:
        if self._pipeline_runner is not None:
            self._pipeline_runner(action)
            return
        if action == "start":
            self.on_start_recording()
        elif action == "stop":
            self.on_stop_recording()

    def _refresh_debug_window(self):
        if not hasattr(self, "main_window"):
            return
        state_value = getattr(self, "state", RecordingState.IDLE).value
        self.main_window.update_state(state_value, self._last_session_id)
        self.main_window.update_text_results(self._latest_raw_text, self._latest_cleaned_text)
        self.main_window.update_timings(self._latest_timings)

        # Memory diagnostic: read stream buffer from active processor thread
        buffer_mb = 0.0
        total_mb = 0.0
        processor = getattr(self, "_processor_thread", None)
        if processor is not None and processor.isRunning():
            buffer_mb = processor.stream_buffer_memory_mb
            total_samples = getattr(processor, "_total_recording_samples", 0)
            total_mb = (total_samples * 2) / (1024.0 * 1024.0)  # int16 samples

        # Update both main window and debug dashboard window with live data
        latency_summary = ""
        try:
            if hasattr(self, "latency_tracker") and self.latency_tracker is not None:
                latency_summary = self.latency_tracker.summary()
                self.main_window.update_latency_summary(latency_summary)
        except Exception:
            pass

        try:
            if hasattr(self, "debug_window"):
                self.debug_window.update_state(state_value, self._last_session_id)
                self.debug_window.update_text_results(
                    self._latest_raw_text, self._latest_cleaned_text
                )
                self.debug_window.update_timings(self._latest_timings)
                self.debug_window.update_memory(buffer_mb, total_mb)
                if latency_summary:
                    self.debug_window.update_latency_summary(latency_summary)
        except Exception:
            pass

        self._update_metrics()

        if hasattr(self.main_window, "update_memory"):
            self.main_window.update_memory(buffer_mb, total_mb)

        if hasattr(self, "tray"):
            self.tray.update_runtime_state(state_value)

    def _update_metrics(self):
        if not hasattr(self, "main_window"):
            return
        dashboard = self.session_store.get_dashboard_metrics()
        try:
            enhanced = self.enhanced_insights.get_dashboard_insights()
            dashboard["enhanced"] = enhanced
            daily_counts = self.session_store.get_daily_word_counts(days=91)
            dashboard["daily_counts"] = daily_counts
            achievements = self.enhanced_insights.get_achievements()
            dashboard["achievements"] = achievements
            dashboard["top_phrases"] = self.enhanced_insights.get_phrase_rankings(limit=5)
            dashboard["app_usage"] = self.enhanced_insights.get_app_usage()
        except Exception as e:
            logger.error("failed_to_get_enhanced_insights", error=str(e))
        self.main_window.update_metrics(dashboard)
        latest = dashboard.get("latest")
        if latest:
            self.main_window.update_insight(
                latest["insight_summary"],
                latest["insight_suggestion"],
                latest["clarity_score"],
                latest["conciseness_score"],
            )

    def _start_hotkey_listener(self):
        try:
            if self.hotkey_handler is None:
                return False
            self.hotkey_handler.start_listening()
            self._update_readiness_status()
            return True
        except Exception:
            logger.error("hotkey_listener_start_failed", exc_info=True)
            self.main_window.update_hotkey_status("F9 unavailable")
            self.show_toast(
                "F9 hotkey unavailable — another app may be blocking it. Try changing it in Settings",
                warning=True,
            )
            return False

    def show_toast(self, message, warning=False, duration_ms=4000):
        # Close any existing toast before showing a new one to prevent zombie windows
        existing = getattr(self, "_active_toast", None)
        if existing is not None:
            try:
                existing.close()
            except RuntimeError:
                pass  # already destroyed by Qt
        self._active_toast = Toast(message, warning=warning, duration_ms=duration_ms)
        self._active_toast.show()

    def _do_undo_injection(self):
        if self.injector is None:
            return
        success, msg = self.injector.undo_last_inject()
        if success:
            self.show_toast("Undo: previous clipboard restored — paste (Ctrl+V) to recover")
        else:
            logger.debug("undo_unavailable", reason=msg)

    def show_settings(self):
        """Open settings in-app (inside the main window) instead of a separate dialog."""
        self.main_window.show()
        self.main_window.raise_()
        self.main_window.activateWindow()
        self.main_window.navigate_to_settings(save_callback=self._apply_settings)

    def _apply_settings(self):
        """Post-save logic — reload hotkeys, transcriber, AI processor, and UI."""
        if self.hotkey_handler is not None:
            self.hotkey_handler.stop_listening()
        hotkey = str(self.config.get("hotkey") or "f9")
        mode = str(self.config.get("hotkey_mode") or "toggle")
        HotkeyHandler = _get_hotkey_handler()
        self.hotkey_handler = HotkeyHandler(
            hotkey=hotkey,
            mode=mode,
            start_callback=self.hotkey_bridge.start_requested.emit,
            stop_callback=self.hotkey_bridge.stop_requested.emit,
            cancel_callback=self.hotkey_bridge.cancel_requested.emit,
        )
        self._start_hotkey_listener()

        # Re-register undo hotkey on the new handler instance.
        try:
            if self.hotkey_handler is not None and self.hotkey_handler.backend == "pynput":
                self.hotkey_handler.add_hotkey(
                    "ctrl+shift+z",
                    lambda: self.hotkey_bridge.ui_callback.emit(self._do_undo_injection),
                )
                logger.info("undo_hotkey_re_registered")
        except Exception as e:
            logger.warning("undo_hotkey_re_register_failed", error=str(e))

        if self.transcriber is not None:
            self.transcriber.transcription_quality = str(
                self.config.get("transcription_quality", "balanced")
            )
            self.transcriber.denoise_enabled = bool(self.config.get("denoise_enabled", False))

        if self.ai_processor is not None:
            self.ai_processor.writing_mode = self.config.get("writing_mode", "clean")
            self.ai_processor.ai_provider = self.config.get("ai_provider", "gemini")
            self.ai_processor.ollama_model = self.config.get("ollama_model", "llama3.2:1b")
            self.ai_processor.ollama_url = self.config.get(
                "ollama_url", "http://localhost:11434"
            ).rstrip("/")
            self.ai_processor.update_api_keys(
                groq_key=os.environ.get("GROQ_API_KEY", ""),
                gemini_key=os.environ.get("GEMINI_API_KEY", ""),
            )

        from audio.languages import compatible_model

        language = self.config.get("speech_language", "en")
        new_model_size = compatible_model(str(self.config.get("model_size") or "base"), language)
        new_cpu_threads = int(self.config.get("cpu_threads", 0))
        if (
            self._current_model_size != new_model_size
            or (
                self.transcriber is not None
                and getattr(self.transcriber, "speech_language", "en") != language
            )
            or self._current_cpu_threads != new_cpu_threads
        ):
            self._current_model_size = new_model_size
            self._current_cpu_threads = new_cpu_threads
            self._load_transcriber_async(new_model_size)

        self.tray.update_status(self.config.get("hotkey_mode"), self.config.get("ai_enabled"))
        scope = self.config.get("ui_font_scope", "app")
        self.overlay.set_text_font(
            self.config.get("ui_font_family", "Segoe UI")
            if scope in ("app", "overlay")
            else "Segoe UI",
            self.config.get("ui_font_size", 14) if scope in ("app", "overlay") else 14,
        )
        self.overlay.set_reduced_motion(bool(self.config.get("reduced_motion", False)))
        self.overlay.set_hands_free(self.config.get("hotkey_mode", "toggle") != "hold")
        self.recorder.input_device = self.config.get("microphone_device", "") or None
        self.overlay.set_idle_visible(bool(self.config.get("show_rota_bar", False)))
        if self.config.get("show_rota_bar", False):
            self.overlay.show_overlay()
        elif self.state == RecordingState.IDLE:
            self.overlay.hide_overlay()
        self.main_window.home_page.refresh_config()
        self.main_window.history_page.ai_processor = (
            self.ai_processor if self.config.get("ai_enabled") else None
        )

        if hasattr(self.main_window, "apply_font_settings"):
            self.main_window.apply_font_settings()
        self.main_window._history_signature = None
        self.main_window.refresh_history()

    def show_history(self):
        self.main_window._select_page("history")
        self.show_main_window()

    def toggle_mode(self):
        current = self.config.get("hotkey_mode")
        new_mode = "toggle" if current == "hold" else "hold"
        self.config.set("hotkey_mode", new_mode)
        self.config.save()
        if self.hotkey_handler is not None:
            self.hotkey_handler.set_mode(new_mode)
        self.tray.update_status(new_mode, self.config.get("ai_enabled"))
        self.main_window.home_page.refresh_config()
        self.overlay.set_hands_free(new_mode != "hold")

    def toggle_ai(self):
        enabled = not self.config.get("ai_enabled")
        self.config.set("ai_enabled", enabled)
        self.config.save()
        self.tray.update_status(self.config.get("hotkey_mode"), enabled)

    def exit_app(self):
        loader = getattr(self, "_transcriber_thread", None)
        if loader is not None and loader.isRunning():
            if not self._exit_pending:
                self._exit_pending = True
                loader.finished.connect(self.exit_app, Qt.ConnectionType.QueuedConnection)
            loader.requestInterruption()
            if not loader.isRunning():
                QTimer.singleShot(0, self.exit_app)
            return
        worker = self._processor_thread
        if worker is not None and worker.isRunning():
            # Reject already-queued results while completing a requested exit.
            self._processing_session_id = None
            if not self._exit_pending:
                self._exit_pending = True
                worker.finished.connect(self.exit_app, Qt.ConnectionType.QueuedConnection)
                self.show_toast("Finishing the saved recording, then quitting.")
            self.recorder.stop()
            worker.requestInterruption()
            worker.quit()
            if not worker.isRunning():
                QTimer.singleShot(0, self.exit_app)
            return
        history_worker = getattr(self.main_window.history_page, "_worker", None)
        if history_worker is not None and history_worker.isRunning():
            self._exit_pending = False
            self.show_toast("Finishing the history update. Try quitting again in a moment.")
            return
        if self._instance_wake_notifier is not None:
            self._instance_wake_notifier.setEnabled(False)
            self._instance_wake_notifier.deleteLater()
            self._instance_wake_notifier = None
        if self._instance_listen_sock is not None:
            try:
                self._instance_listen_sock.close()
            except OSError:
                pass
            self._instance_listen_sock = None
        release_instance_mutex()
        log_handler = getattr(self, "_log_handler", None)
        if log_handler is not None:
            logging.getLogger().removeHandler(log_handler)
            self._log_handler = None
        if self.hotkey_handler is not None:
            self.hotkey_handler.stop_listening()
        self.recorder.stop()
        if self._transcriber_thread is not None and self._transcriber_thread.isRunning():
            self._transcriber_thread.quit()
            self._transcriber_thread.wait(1000)
        if self._inference_process is not None:
            self._inference_process.close()

        # Auto-backup on exit
        if hasattr(self, "_backup_manager") and self._backup_manager is not None:
            try:
                self._backup_manager.backup_now()
                self._backup_manager.stop()
            except Exception:
                pass

        # Clear crash flag — this was a graceful exit
        _clear_crash_flag()
        self.app.quit()

    def _schedule_update_check(self):
        """Check for updates 8 seconds after startup so it doesn't slow launch."""
        QTimer.singleShot(8000, self._start_update_check)

    def _start_update_check(self):
        from app.version import __version__
        from services.updater import check_for_update

        def on_update_found(latest: str, url: str) -> None:
            # Marshal to Qt main thread
            self.hotkey_bridge.ui_callback.emit(lambda: self._show_update_toast(latest, url))

        check_for_update(__version__, on_update_found)

    def _report_bug_from_tray(self) -> None:
        """Open GitHub new-issue page. If there's a recent error, pre-fill it."""
        last_err = getattr(self.main_window, "_last_error_message", "")
        title = f"Bug: {last_err[:80]}" if last_err else "Bug report"
        body = build_error_body(
            error_detail=last_err or "(describe the issue here)",
            context="Reported via tray menu",
        )
        open_github_report(title, body)

    def _report_processing_error(self, err_msg: str, traceback_text: str = "") -> None:
        """Show a dialog letting the user send a processing error to GitHub."""
        from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

        dlg = QDialog(self.main_window)
        dlg.setWindowTitle("Rota — Processing Error")
        dlg.setFixedWidth(460)
        dlg.setStyleSheet("""
            QDialog { background: #1A1A1D; color: #E8E8EA; }
            QLabel { color: #E8E8EA; background: transparent; }
            QLabel#Title { font-size: 15px; font-weight: 700; color: #F0F0F2; }
            QLabel#Body { font-size: 13px; color: #A0A0A5; }
            QPushButton {
                background: rgba(255,255,255,0.06); color: #A0A0A5;
                border: 1px solid rgba(255,255,255,0.14); border-radius: 8px;
                padding: 8px 18px; font-size: 13px;
            }
            QPushButton:hover { background: rgba(255,255,255,0.12); color: #F0F0F2; }
            QPushButton#ReportBtn {
                background: rgba(134,239,172,0.1); color: #86EFAC;
                border: 1px solid rgba(134,239,172,0.3);
            }
            QPushButton#ReportBtn:hover { background: rgba(134,239,172,0.2); }
        """)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(12)

        title_lbl = QLabel("Processing error")
        title_lbl.setObjectName("Title")
        lay.addWidget(title_lbl)

        body_lbl = QLabel(
            f"{err_msg[:160]}\n\n"
            "Click 'Send Report' to open a pre-filled GitHub issue — "
            "review the details, then submit."
        )
        body_lbl.setObjectName("Body")
        body_lbl.setWordWrap(True)
        lay.addWidget(body_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dlg.reject)

        report_btn = QPushButton("Send Report")
        report_btn.setObjectName("ReportBtn")

        def _send():
            body = build_error_body(
                error_detail=err_msg,
                traceback_text=traceback_text,
                context="Processing pipeline error",
            )
            open_github_report(f"Bug: processing error — {err_msg[:60]}", body)
            dlg.accept()

        report_btn.clicked.connect(_send)

        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        btn_row.addWidget(report_btn)
        lay.addLayout(btn_row)

        dlg.exec()

    def _show_update_toast(self, latest: str, url: str) -> None:
        import webbrowser

        self._active_toast = Toast(
            f"Update available: v{latest} — click to download",
            on_click=lambda: webbrowser.open(url),
            duration_ms=10000,
        )
        self._active_toast.show()
        logger.info("update_toast_shown", latest=latest)

    def run(self):
        sys.exit(self.app.exec())
