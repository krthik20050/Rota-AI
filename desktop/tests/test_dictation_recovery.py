"""Recovery contracts with real SQLite, synthetic audio, and fake providers."""

from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from app.processing_pipeline_mixin import ProcessingPipelineMixin
from app.processor_thread import ProcessorThread
from app.recovery_mixin import RecoveryMixin
from app.signal_bridges import RecordingState
from audio.recording_session import RecordingSession
from audio.transcriber import AudioTranscriber
from services.dictation_recovery import DictationRecoveryStore
from ui.components.recovery_panel import RecoveryPanel


def make_session(record_id="original"):
    session = RecordingSession(id=record_id)
    session.app_context = SimpleNamespace(
        app_name="Notepad", process_name="notepad.exe", tone="neutral", category="editor"
    )
    return session


def run_worker(session, transcriber, store, retry_id=None):
    worker = ProcessorThread(session, transcriber, recovery_store=store, retry_id=retry_id)
    results, errors = [], []
    worker.completed.connect(lambda *args: results.append(args))
    worker.error.connect(lambda *args: errors.append(args))
    worker.run()
    return results, errors


def test_worker_failure_restart_retry_keeps_committed_words_once(tmp_path, monkeypatch):
    path = tmp_path / "recovery.db"
    store = DictationRecoveryStore(path)
    session = make_session()
    audio = np.arange(1, 41, dtype=np.float32)
    session.audio_queue.put(audio)
    session.audio_queue.put(None)
    transcriber = AudioTranscriber()
    monkeypatch.setattr("audio.transcriber._MAX_CHUNK_S", 0.001)
    monkeypatch.setattr(transcriber, "_find_split_point", lambda data, target: target)
    recognize = Mock(side_effect=[("first", "groq"), RuntimeError("offline")])
    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", recognize)
    results, errors = run_worker(session, transcriber, store)
    assert not results and errors
    assert session.recovery_saved
    assert store.list_entries()[0]["text"] == "first"
    assert store.list_entries()[0]["status"] == "pending"

    reopened = DictationRecoveryStore(path)
    resumed = Mock(side_effect=[("second", "local"), ("third", "local")])
    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", resumed)
    results, errors = run_worker(make_session("retry"), transcriber, reopened, "original")
    assert not errors
    assert results[0][1] == "first second third"
    np.testing.assert_array_equal(
        np.concatenate([c.args[0] for c in resumed.call_args_list]), audio[16:]
    )
    assert DictationRecoveryStore(path).list_entries()[0]["status"] == "ready"


def test_checkpoint_write_failure_preserves_last_durable_offset(tmp_path, monkeypatch):
    store = DictationRecoveryStore(tmp_path / "recovery.db")
    session = make_session()
    session.audio_queue.put(np.ones(16, dtype=np.float32))
    session.audio_queue.put(None)
    transcriber = AudioTranscriber()
    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", lambda *args: ("words", "groq"))
    monkeypatch.setattr(store, "checkpoint", Mock(side_effect=OSError("disk full")))
    results, errors = run_worker(session, transcriber, store)
    assert errors and not results
    audio, _, progress = store.load("original")
    assert len(audio) == 16
    assert progress == {"next_sample": 0, "texts": [], "backends": []}


def test_completion_write_failure_can_retry_without_repeating_asr(tmp_path, monkeypatch):
    path = tmp_path / "recovery.db"
    store = DictationRecoveryStore(path)
    session = make_session()
    session.audio_queue.put(np.ones(16, dtype=np.float32))
    session.audio_queue.put(None)
    transcriber = AudioTranscriber()
    recognize = Mock(return_value=("all words", "groq"))
    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", recognize)
    monkeypatch.setattr(store, "complete", Mock(side_effect=OSError("disk full")))
    results, errors = run_worker(session, transcriber, store)
    assert errors and not results
    assert store.load("original")[2]["next_sample"] == 16
    results, errors = run_worker(
        make_session("retry"), transcriber, DictationRecoveryStore(path), "original"
    )
    assert not errors and results[0][1] == "all words"
    recognize.assert_called_once()


def test_recovery_completion_only_returns_to_review_and_ignores_stale_result():
    controller = SimpleNamespace(
        _processing_session_id="retry",
        _sessions={"retry": object()},
        _set_state=Mock(),
        _clear_processor_refs=Mock(),
        overlay=Mock(),
        _refresh_recoveries=Mock(),
        show_toast=Mock(),
        injector=Mock(),
        history=Mock(),
    )
    args = ("raw", "cleaned", False, "old", 0.1, 0.1, False, "groq")
    RecoveryMixin._on_recovery_completed(controller, *args)
    controller._set_state.assert_not_called()
    RecoveryMixin._on_recovery_completed(controller, *args[:3], "retry", *args[4:])
    assert not controller._sessions
    assert controller._set_state.call_args.args[0] == RecordingState.IDLE
    controller.injector.inject.assert_not_called()
    controller.history.add_entry.assert_not_called()


def test_panel_distinguishes_partial_ready_and_busy(monkeypatch):
    app = QApplication.instance() or QApplication([])
    clipboard = Mock()
    monkeypatch.setattr(
        "ui.components.recovery_panel.QApplication", SimpleNamespace(clipboard=lambda: clipboard)
    )
    panel = RecoveryPanel()
    entries = [{"id": "one", "created": "2026-10-19", "text": "partial words", "status": "pending"}]
    panel.set_entries(entries)
    assert panel.retry.isEnabled() and panel.delete.isEnabled()
    assert panel.copy.text() == "Copy partial text"
    panel.copy.click()
    clipboard.setText.assert_called_once_with("partial words")
    panel.set_entries(entries, busy=True)
    assert not panel.retry.isEnabled() and not panel.delete.isEnabled()
    entries[0].update(status="ready", text="complete words")
    panel.set_entries(entries)
    assert not panel.retry.isEnabled() and panel.copy.isEnabled()
    assert panel.preview.toPlainText() == "complete words"
    panel.close()
    app.processEvents()


def test_store_delete_and_invalid_audio(tmp_path):
    store = DictationRecoveryStore(tmp_path / "recovery.db")
    with pytest.raises(ValueError):
        store.create("bad", np.array([np.nan]), {})
    store.create("one", np.ones(16), {})
    store.delete("one")
    assert not store.list_entries()
    with pytest.raises(ValueError):
        store.load("one")


@pytest.mark.parametrize("empty", [False, True])
def test_handled_command_or_silence_removes_saved_audio(tmp_path, monkeypatch, empty):
    monkeypatch.setattr("app.processing_pipeline_mixin.QTimer.singleShot", lambda *args: None)
    store = DictationRecoveryStore(tmp_path / "recovery.db")
    store.create("original", np.ones(16), {})
    store.complete("original", "" if empty else "scratch that")
    session = make_session()
    session.recovery_id = session.id
    session.recovery_saved = True
    controller = Mock()
    controller.recovery_store = store
    controller._processing_session_id = session.id
    controller._sessions = {session.id: session}
    controller._last_recording_seconds = 1.0
    controller._handle_voice_edit_command.return_value = (True, True, "Edited")
    controller._discard_completed_recovery = lambda s: RecoveryMixin._discard_completed_recovery(
        controller, s
    )
    text = "" if empty else "scratch that"
    ProcessingPipelineMixin.on_processing_finished(
        controller, text, text, False, session.id, 0.1, 0, False, "groq"
    )
    assert not store.list_entries()
    controller.injector.inject.assert_not_called()


def test_successful_output_cleanup_failure_retains_recording(tmp_path, monkeypatch):
    store = DictationRecoveryStore(tmp_path / "recovery.db")
    store.create("original", np.ones(16), {})
    session = make_session()
    session.recovery_id, session.recovery_saved = "original", True
    monkeypatch.setattr(store, "delete", Mock(side_effect=OSError("locked")))
    controller = SimpleNamespace(recovery_store=store, _refresh_recoveries=Mock())
    RecoveryMixin._discard_completed_recovery(controller, session)
    assert store.load("original")[0].size == 16


def test_streamed_prefix_survives_tail_failure_and_restart(tmp_path, monkeypatch):
    store = DictationRecoveryStore(tmp_path / "live.db")
    session = make_session()
    prefix = np.r_[np.full(48000, 0.1), np.zeros(5120)].astype("float32")
    tail = np.full(16000, 0.12, dtype="float32")
    for chunk in (prefix[:-5120], prefix[-5120:], tail, None):
        session.audio_queue.put(chunk)
    transcriber = AudioTranscriber()
    recognize = Mock(side_effect=[("Remember the date.", "groq"), RuntimeError("offline")])
    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", recognize)
    results, errors = run_worker(session, transcriber, store)
    assert errors and not results
    saved, _, cursor = store.load(session.id)
    np.testing.assert_array_equal(saved, np.r_[prefix, tail])
    assert cursor["next_sample"] == len(prefix)
    assert cursor["texts"] == ["Remember the date."]
    resumed = Mock(return_value=("Friday.", "local"))
    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", resumed)
    results, errors = run_worker(make_session("retry"), transcriber, store, session.id)
    assert not errors
    np.testing.assert_array_equal(resumed.call_args.args[0], tail)
    assert results[0][0] == "Remember the date. Friday."
