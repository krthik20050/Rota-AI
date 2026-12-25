"""Measured stop latency, with synthetic monotonic clocks and no OS delivery."""

from unittest.mock import Mock

import pytest

from app.processing_pipeline_mixin import ProcessingPipelineMixin
from app.signal_bridges import RecordingState
from audio.recording_session import RecordingSession
from telemetry.latency_tracker import LatencyTracker, SessionTimings


def test_stop_timestamp_precedes_field_read_and_recorder_shutdown(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("app.processing_pipeline_mixin.time.perf_counter", lambda: clock[0])
    monkeypatch.setattr("app.processing_pipeline_mixin.QTimer.singleShot", lambda *args: None)
    session = RecordingSession(id="stop")
    session.start_time -= 60
    app = Mock()
    app.state = RecordingState.LISTENING
    app._active_session = session

    def read_field():
        assert session.stop_requested_at == 100.0
        clock[0] += 2
        return "field"

    def stop_recorder(received):
        assert received is session
        assert session.stop_requested_at == 100.0
        clock[0] += 1

    monkeypatch.setattr("app.processing_pipeline_mixin.read_focused_field_text", read_field)
    app.recorder.stop.side_effect = stop_recorder
    ProcessingPipelineMixin.on_stop_recording(app)
    assert session.stop_requested_at == 100.0
    assert clock[0] == 103.0


@pytest.mark.parametrize(
    "stop_time,internal,success,expected",
    [
        (100.0, False, True, 4000.0),
        (104.0, False, True, 0.0),
        (None, False, True, None),
        (100.0, True, True, None),
        (100.0, False, False, None),
    ],
)
def test_completion_records_attempt_clock_not_capture_or_stage_sum(
    monkeypatch, stop_time, internal, success, expected
):
    monkeypatch.setattr("app.processing_pipeline_mixin.time.perf_counter", lambda: 104.0)
    monkeypatch.setattr("app.processing_pipeline_mixin.QTimer.singleShot", lambda *args: None)
    monkeypatch.setattr("app.processing_pipeline_mixin.threading.Thread", Mock())
    events = Mock()
    monkeypatch.setattr("app.processing_pipeline_mixin.log_event", events)
    session = RecordingSession(id="metric", stop_requested_at=stop_time)
    app = Mock()
    app._processing_session_id = session.id
    app._sessions = {session.id: session}
    app._practice_session_id = None
    app._hub_session_id = session.id if internal else None
    app._last_recording_seconds = 60.0
    app._handle_voice_edit_command.return_value = (False, False, "")
    app.snippets.expand.side_effect = lambda text: text
    app.snippets.cursor_marker.return_value = "__CURSOR_MARKER__"
    app.injector.inject.return_value = (success, "Paste shortcut attempted")
    app.injector.last_delivery_status = "attempted"
    app._latency_tracker = LatencyTracker()
    ProcessingPipelineMixin.on_processing_finished(
        app, "raw words", "Clean words.", False, session.id, 0.25, 0.5, False, "groq"
    )
    measured = app._latency_tracker.latest()
    assert measured is not None
    assert measured.stop_to_paste_attempt_ms == expected
    assert measured.recording_ms == 60000.0
    event = next(call for call in events.call_args_list if call.args[0] == "injection_end")
    assert event.kwargs["stop_to_paste_attempt_ms"] == expected


def test_percentiles_exclude_missing_but_preserve_zero_and_use_rolling_window():
    tracker = LatencyTracker(window_size=5)
    for value in [9999, None, 0, 100, 200, 300]:
        tracker.record(SessionTimings(stop_to_paste_attempt_ms=value))
    result = tracker.paste_attempt_percentiles
    assert result == {"count": 4, "p50_ms": 150.0, "p95_ms": 285.0}
    assert "4 samples" in tracker.summary()
    assert "receipt is not verified" in tracker.summary()


def test_missing_invalid_and_single_sample_percentiles():
    tracker = LatencyTracker()
    for value in [None, -1, float("nan"), float("inf")]:
        tracker.record(SessionTimings(stop_to_paste_attempt_ms=value))
    assert tracker.paste_attempt_percentiles == {"count": 0, "p50_ms": None, "p95_ms": None}
    assert "no samples" in tracker.summary()
    tracker.record(SessionTimings(stop_to_paste_attempt_ms=0.0))
    assert tracker.paste_attempt_percentiles == {"count": 1, "p50_ms": 0.0, "p95_ms": 0.0}


def test_legacy_dictionary_does_not_invent_zero_stop_latency():
    tracker = LatencyTracker()
    tracker.record_from_dict({"transcription_ms": "50 ms"})
    assert tracker.latest().stop_to_paste_attempt_ms is None
    tracker.record_from_dict({"stop_to_paste_attempt_ms": "0 ms"})
    assert tracker.latest().stop_to_paste_attempt_ms == 0.0
    tracker.record_from_dict({"stop_to_paste_attempt_ms": "unavailable"})
    assert tracker.latest().stop_to_paste_attempt_ms is None


def test_recording_starts_after_security_check_before_media_and_context(monkeypatch):
    from app.hotkey_mixin import HotkeyMixin

    app = Mock()
    app.state = RecordingState.IDLE
    app._exit_pending = False
    app._processor_thread = None
    app._dictation_target = None
    app._sessions = {}
    events = []

    def target():
        events.append("target")
        return {"is_text_field": True, "uia_id": (1, 2)}

    monkeypatch.setattr("app.hotkey_mixin.get_focused_field_info", target)
    monkeypatch.setattr("app.hotkey_mixin.get_active_app", lambda: events.append("context"))
    app.audio_controller.pause_or_mute.side_effect = lambda: events.append("media")
    app.recorder.start.side_effect = lambda session: events.append("mic")
    HotkeyMixin.on_start_recording(app)
    assert events[:2] == ["target", "mic"]
    assert "media" in events and "context" in events
    app.recorder.start.reset_mock()
    monkeypatch.setattr("app.hotkey_mixin.get_focused_field_info", lambda: {"is_secure": True})
    HotkeyMixin.on_start_recording(app)
    app.recorder.start.assert_not_called()


def test_early_cleanup_short_phrase_only_reuses_identical_transcript():
    from concurrent.futures import Future

    from ai.live_cleanup import LiveCleanup

    preview = LiveCleanup(Mock(), "auto", Mock(category="prompt"))
    preview.close()
    preview.pool = Mock()
    done = Future()
    done.set_result("Book the studio for Friday.")
    preview.pool.submit.return_value = done
    preview.offer("book the studio for Friday.")
    assert preview.split("book the studio for Friday.") == ("Book the studio for Friday.", "")
    extended = "book the studio for Friday. Actually, Saturday."
    assert preview.split(extended) == ("", extended)
    preview.close()


def test_browser_speech_hint_is_scoped_and_does_not_replace_user_terms():
    import numpy as np

    from audio.transcriber import AudioTranscriber

    t = AudioTranscriber()
    t._initial_prompt = ""
    client = Mock()
    t._groq_client = client
    request = client.audio.transcriptions.create
    request.return_value = "Leave the Xbox on the table."
    wave = np.ones(8000, dtype=np.float32)
    ctx = Mock(process_name="brave.exe")
    assert t._transcribe_groq(wave, ctx) == "Leave the Xbox on the table."
    assert "text box" in request.call_args.kwargs["prompt"]
    request.return_value = request.call_args.kwargs["prompt"]
    assert not t._transcribe_groq(wave, ctx)
    t._transcribe_groq(wave, Mock(process_name="notepad.exe"))
    assert "prompt" not in request.call_args.kwargs
    t._initial_prompt = "custom terms"
    t._transcribe_groq(wave, ctx)
    assert request.call_args.kwargs["prompt"] == "custom terms"
