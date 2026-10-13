"""Regression coverage for cancellation, truthful failures and nonactivating recovery."""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtWidgets import QApplication

from app.hotkey_mixin import HotkeyMixin
from app.processing_pipeline_mixin import ProcessingPipelineMixin
from app.recording_state_mixin import RecordingStateMixin
from app.signal_bridges import RecordingState
from audio.hotkey import HotkeyHandler
from audio.recording_session import RecordingSession
from ui.overlay.pill_overlay import PillOverlay
from ui.overlay.pill_state import PillState


class CancelHarness(HotkeyMixin, RecordingStateMixin):
    def __init__(self, state, stopped):
        session = RecordingSession(id="cancel-test")
        self.state = state
        self._state_lock = threading.RLock()
        self._last_session_id = session.id
        self._active_session = session if state == RecordingState.LISTENING else None
        self._sessions = {session.id: session}
        self._processing_session_id = session.id
        self.recorder = SimpleNamespace(is_recording=state == RecordingState.LISTENING, stop=Mock())
        self.audio_controller = SimpleNamespace(resume_or_unmute=Mock())
        self._duration_timer = Mock()
        self._processing_timeout_timer = Mock()
        self._cancel_processor_thread = Mock(return_value=stopped)
        self._cleanup_processor_thread = Mock()
        self._refresh_debug_window = Mock()
        self.main_window = Mock()
        self.overlay = Mock()
        self.show_toast = Mock()
        self.hotkey_handler = SimpleNamespace(reset_recording=Mock())


@pytest.mark.parametrize("state", [RecordingState.LISTENING, RecordingState.PROCESSING])
def test_cancel_returns_idle_and_invalidates_queued_results(state):
    app = CancelHarness(state, True)
    app._cancel_recording()
    assert app.state == RecordingState.IDLE
    assert app._active_session is None
    assert app._processing_session_id is None
    assert not app._sessions
    app._cleanup_processor_thread.assert_called_once()
    app.hotkey_handler.reset_recording.assert_called_once()


def test_cancel_keeps_ownership_when_worker_will_not_stop():
    app = CancelHarness(RecordingState.PROCESSING, False)
    app._cancel_recording()
    app._cleanup_processor_thread.assert_not_called()
    app.show_toast.assert_called_once()
    assert app.state == RecordingState.IDLE


def test_escape_callback_resets_listener_without_starting_recording():
    cancelled = Mock()
    handler = HotkeyHandler(hotkey="f9", cancel_callback=cancelled)
    handler._is_recording = True
    handler._on_keyboard_press(SimpleNamespace(name="esc"))
    cancelled.assert_called_once()
    assert not handler._is_recording
    assert not handler._is_key_pressed


def test_timeout_is_not_reported_as_no_speech(monkeypatch):
    monkeypatch.setattr(QTimer, "singleShot", lambda *args: None)
    session = RecordingSession(id="timeout-test")
    app = SimpleNamespace(
        _processing_session_id=session.id,
        _processing_timeout_timer=Mock(),
        _sessions={session.id: session},
        _last_recording_seconds=2,
        _clear_processor_refs=Mock(),
        _refresh_debug_window=Mock(),
        _set_state=Mock(),
        overlay=Mock(),
        show_toast=Mock(),
    )
    ProcessingPipelineMixin.on_processing_error(app, "Timed out", session.id, "", "FAIL_TIMEOUT")
    app.overlay.show_success.assert_not_called()
    app.overlay.show_error.assert_called_once()
    app.show_toast.assert_called_once()


def test_overlay_error_is_readable_stops_waveform_and_opens_recovery(monkeypatch):
    application = QApplication.instance() or QApplication([])
    monkeypatch.setattr("ui.overlay.pill_overlay.play_haptic", lambda *args: None)
    bar = PillOverlay()
    bar.set_reduced_motion(True)
    bar.show_listening()
    bar.show_error("Saved - open Hub")
    assert bar._text_opacity == 1.0
    assert bar._waveform.isHidden()
    assert not bar._waveform._timer.isActive()
    assert bar.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    recovery = Mock()
    bar.recovery_requested.connect(recovery)
    bar._drag_offset = QPointF(10, 10)
    bar.mouseReleaseEvent(Mock())
    recovery.assert_called_once()
    bar._custom_pos = (100000, 100000)
    rect = bar._target_rect(bar.STATE_WIDTHS[PillState.ERROR])
    assert application.primaryScreen().availableGeometry().contains(rect)
    bar.close()


def test_unexpected_injection_exception_keeps_transcript_in_history(monkeypatch):
    monkeypatch.setattr(QTimer, "singleShot", lambda *args: None)
    session = RecordingSession(id="recover-insertion")
    saved = []
    app = SimpleNamespace(
        _processing_session_id=session.id,
        _sessions={session.id: session},
        _processing_timeout_timer=Mock(),
        _last_recording_seconds=2,
        _maybe_notify_backend_fallback=Mock(),
        _handle_voice_edit_command=lambda *args: (False, False, ""),
        snippets=SimpleNamespace(expand=lambda text: text),
        history=SimpleNamespace(add_entry=lambda *args: saved.append(args)),
        main_window=Mock(),
        injector=Mock(),
        overlay=Mock(),
        _set_state=Mock(),
        _clear_processor_refs=Mock(),
        _refresh_debug_window=Mock(),
        show_toast=Mock(),
    )
    app.injector.inject.side_effect = RuntimeError("Target disappeared")
    ProcessingPipelineMixin.on_processing_finished(
        app, "raw words", "Clean words.", False, session.id, 0.1, 0.1, False, "local"
    )
    assert saved == [("raw words", "Clean words.", False)]
    app.overlay.show_success.assert_not_called()
    app.overlay.show_error.assert_called_once()
    assert app._latest_cleaned_text == "Clean words."


@pytest.mark.parametrize("module_name", ["plat.macos_hotkey", "plat.linux_hotkey"])
def test_platform_escape_cancels_only_active_recording(module_name):
    import importlib

    module = importlib.import_module(module_name)
    callback = Mock()
    handler = module.HotkeyHandler(hotkey="f9", cancel_callback=callback)
    handler._handle_cancel()
    callback.assert_not_called()
    handler._is_recording = True
    handler._is_key_pressed = True
    handler._handle_cancel()
    callback.assert_called_once()
    assert not handler.is_recording
    assert not handler._is_key_pressed
    handler._handle_cancel()
    callback.assert_called_once()
    handler._is_recording = True
    handler.reset_recording()
    assert not handler.is_recording


def test_outcomes_are_explicit_and_accessible(monkeypatch):
    from ui.overlay.pill_state import PillOutcome

    application = QApplication.instance() or QApplication([])
    monkeypatch.setattr("ui.overlay.pill_overlay.play_haptic", lambda *args: None)
    bar = PillOverlay()
    bar.set_reduced_motion(True)
    bar.set_hands_free(False)
    for outcome in PillOutcome:
        bar.show_outcome(outcome)
        assert bar.get_outcome() == outcome
        assert "Hold to talk" in bar.accessibleName()
        assert bar.accessibleDescription()
        assert bar._text_opacity == 1.0
    bar.show_error("Unknown service exception")
    assert bar.get_outcome() == PillOutcome.TRANSCRIPTION_FAILURE
    bar.show_error("Connection failed", PillOutcome.NETWORK_FAILURE)
    assert bar.get_outcome() == PillOutcome.NETWORK_FAILURE
    assert "connection" in bar.accessibleDescription().lower()
    bar.set_hands_free(True)
    assert "Hands-free" in bar.accessibleName()
    bar.close()
    application.processEvents()


def test_history_write_failure_does_not_claim_saved_recovery(monkeypatch):
    monkeypatch.setattr(QTimer, "singleShot", lambda *args: None)
    session = RecordingSession(id="unsaved-recovery")
    app = SimpleNamespace(
        _processing_session_id=session.id,
        _sessions={session.id: session},
        _processing_timeout_timer=Mock(),
        _last_recording_seconds=2,
        _maybe_notify_backend_fallback=Mock(),
        _handle_voice_edit_command=lambda *args: (False, False, ""),
        snippets=SimpleNamespace(expand=lambda text: text),
        history=SimpleNamespace(add_entry=Mock(side_effect=OSError("disk full"))),
        main_window=Mock(),
        injector=Mock(),
        overlay=Mock(),
        _set_state=Mock(),
        _clear_processor_refs=Mock(),
        _refresh_debug_window=Mock(),
        show_toast=Mock(),
    )
    app.injector.inject.return_value = (False, "Target closed")
    ProcessingPipelineMixin.on_processing_finished(
        app, "raw words", "Clean words.", False, session.id, 0.1, 0.1, False, "local"
    )
    app.main_window.show_unsaved_transcript.assert_called_with("Clean words.")
    messages = [call.args[0] for call in app.overlay.show_error.call_args_list]
    assert "Copy words in Hub" in messages
    assert not any("Saved" in message for message in messages)
