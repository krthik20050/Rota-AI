"""Independent Part 2 recovery boundary checks; synthetic audio/providers only."""

from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from app.processor_thread import ProcessorThread
from audio.recording_session import RecordingSession
from audio.transcriber import AudioTranscriber
from services.dictation_recovery import DictationRecoveryStore


def session_with(audio):
    session = RecordingSession(id="review-recording")
    session.app_context = SimpleNamespace(
        app_name="Notepad", process_name="notepad.exe", tone="neutral", category="editor"
    )
    session.audio_queue.put(audio)
    session.audio_queue.put(None)
    return session


def test_quiet_non_silent_recording_reaches_asr_and_recovery(tmp_path):
    store = DictationRecoveryStore(tmp_path / "recoveries.db")
    transcriber = Mock()
    transcriber.transcribe_array_with_backend.return_value = ("quiet words", "groq")
    worker = ProcessorThread(
        session_with(np.full(16000, 0.001, dtype=np.float32)), transcriber, recovery_store=store
    )
    worker.run()
    transcriber.transcribe_array_with_backend.assert_called_once()
    assert store.list_entries()[0]["text"] == "quiet words"


def test_reopened_store_resumes_only_remaining_samples(tmp_path, monkeypatch):
    path = tmp_path / "recoveries.db"
    audio = np.arange(1, 41, dtype=np.float32)
    store = DictationRecoveryStore(path)
    progress = store.create("recording", audio, {})
    transcriber = AudioTranscriber()
    monkeypatch.setattr("audio.transcriber._MAX_CHUNK_S", 0.001)
    monkeypatch.setattr(transcriber, "_find_split_point", lambda data, target: target)

    def recognize(segment, context=None):
        if segment[0] != 1:
            raise RuntimeError("network failure")
        return "first words", "groq"

    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", recognize)
    try:
        transcriber.transcribe_array_with_backend(
            audio,
            progress=progress,
            checkpoint=lambda candidate: store.checkpoint("recording", candidate),
        )
    except RuntimeError:
        pass
    restarted = DictationRecoveryStore(path)
    restored_audio, _, restored_progress = restarted.load("recording")
    calls = []

    def recovered(segment, context=None):
        calls.append(segment.copy())
        return str(int(segment[0])), "local"

    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", recovered)
    text, backend = transcriber.transcribe_array_with_backend(
        restored_audio,
        progress=restored_progress,
        checkpoint=lambda candidate: restarted.checkpoint("recording", candidate),
    )
    assert text == "first words 17 33"
    assert backend == "groq+local"
    np.testing.assert_array_equal(np.concatenate(calls), audio[16:])
    restarted.complete("recording", text)
    assert DictationRecoveryStore(path).list_entries()[0]["status"] == "ready"


def test_timeout_rejects_late_result_and_keeps_durable_worker_owned():
    from app.processing_pipeline_mixin import ProcessingPipelineMixin
    from app.recording_state_mixin import RecordingStateMixin
    from app.signal_bridges import RecordingState
    from app.thread_lifecycle_mixin import ThreadLifecycleMixin

    worker = Mock(recovery_store=object())
    worker.isRunning.return_value = True
    host = SimpleNamespace(
        _processor_thread=worker,
        state=RecordingState.PROCESSING,
        _processing_session_id="late",
        _last_session_id=None,
        _sessions={"late": object()},
        _set_error_state=Mock(),
        overlay=Mock(),
        main_window=Mock(),
        show_toast=Mock(),
        _refresh_recoveries=Mock(),
        injector=Mock(),
    )
    host._cleanup_processor_thread = lambda sid: ThreadLifecycleMixin._cleanup_processor_thread(
        host, sid
    )
    RecordingStateMixin._on_processing_timeout(host)
    assert host._processing_session_id is None
    assert host._processor_thread is worker
    assert "late" not in host._sessions
    worker.requestInterruption.assert_called_once()
    worker.terminate.assert_not_called()
    worker.wait.assert_not_called()
    ProcessingPipelineMixin.on_processing_finished(
        host, "late words", "late words", False, "late", 1.0, 0.0, False, "groq"
    )
    host.injector.inject.assert_not_called()


def test_cancellation_never_force_terminates_durable_worker():
    from app.thread_lifecycle_mixin import ThreadLifecycleMixin

    worker = Mock(recovery_store=object())
    worker.isRunning.return_value = True
    worker.wait.return_value = False
    host = SimpleNamespace(_processor_thread=worker)
    assert not ThreadLifecycleMixin._cancel_processor_thread(
        host, SimpleNamespace(id="pending"), "user cancelled"
    )
    assert host._processor_thread is worker
    worker.requestInterruption.assert_called_once()
    worker.terminate.assert_not_called()


def test_retry_starts_bounded_deadline_before_worker(monkeypatch):
    from app import recovery_mixin
    from app.signal_bridges import RecordingState

    worker = Mock()
    events = []
    worker.start.side_effect = lambda: events.append("worker")
    monkeypatch.setattr(recovery_mixin, "ProcessorThread", Mock(return_value=worker))
    store = Mock()
    store.list_entries.return_value = [{"id": "pending", "status": "pending"}]
    store.metadata.return_value = {"app_context": {}, "duration_seconds": 10000}
    timer = Mock()
    timer.start.side_effect = lambda ms: events.append(ms)
    host = SimpleNamespace(
        recovery_store=store,
        state=RecordingState.IDLE,
        _processor_thread=None,
        transcriber=object(),
        _sessions={},
        _on_recovery_completed=Mock(),
        on_processing_error=Mock(),
        _recovery_worker_finished=Mock(),
        _set_state=Mock(),
        overlay=Mock(),
        _processing_timeout_timer=timer,
        _refresh_recoveries=Mock(),
        show_toast=Mock(),
    )
    recovery_mixin.RecoveryMixin._retry_recovery(host, "pending")
    assert events == [300000, "worker"]
    assert host._processor_thread is worker
    host.show_toast.assert_not_called()
