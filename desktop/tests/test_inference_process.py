"""Real Windows-spawn lifecycle tests with synthetic inference, no providers."""

import multiprocessing as mp
import os
import time
from functools import partial
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from app.processor_thread import ProcessorThread
from audio.recording_session import RecordingSession
from audio.transcriber import AudioTranscriber
from services.dictation_recovery import DictationRecoveryStore
from services.inference_process import InferenceProcess


def fake_engine(connection):
    connection.send("ready")
    try:
        while True:
            request_id, operation, settings, payload = connection.recv()
            if operation == "hang":
                while True:
                    time.sleep(1)
            if operation == "crash":
                os._exit(17)
            if operation == "stale":
                request_id -= 1
            connection.send((request_id, True, (os.getpid(), payload)))
    except EOFError:
        pass
    finally:
        connection.close()


def keep_running():
    pass


def model_readiness_engine(connection):
    from services.inference_process import _serve

    def warm_model(self, *, allow_download=False):
        self.model = object()
        assert allow_download

    def recognize(self, audio, context):
        assert self.model is not None or self._local_files_only
        return ("warm model" if self.model is not None else "cached only"), "local"

    AudioTranscriber.ensure_loaded = warm_model
    AudioTranscriber._transcribe_with_fallback = recognize
    _serve(connection)


def test_preparation_warms_the_same_model_used_by_dictation_and_restarts_without_download():
    engine = InferenceProcess(target=model_readiness_engine)
    transcriber = AudioTranscriber()
    transcriber._groq_api_key = ""
    try:
        engine.prepare(transcriber, keep_running)
        assert engine.transcribe(transcriber, np.ones(16), None, keep_running) == (
            "warm model",
            "local",
        )
        engine.close()
        assert engine.transcribe(transcriber, np.ones(16), None, keep_running) == (
            "cached only",
            "local",
        )
    finally:
        engine.close()


def stall_before_receive(connection, ready):
    connection.send("ready")
    ready.set()
    while True:
        time.sleep(1)


def configured_engine(connection):
    # Fake only the provider leaf; exercise the real IPC/settings/cache adapter.
    from audio.transcriber import AudioTranscriber
    from services.inference_process import _serve

    def recognize(self, audio, context):
        self._synthetic_calls = getattr(self, "_synthetic_calls", 0) + 1
        return (
            f"{self._synthetic_calls}:{self.transcription_quality}:{self._initial_prompt}:{context.tone}",
            "local",
        )

    AudioTranscriber._transcribe_with_fallback = recognize
    _serve(connection)


def test_real_child_asr_adapter_caches_service_and_applies_changed_settings():
    engine = InferenceProcess(target=configured_engine)
    transcriber = AudioTranscriber(transcription_quality="fast")
    transcriber._groq_api_key = ""
    transcriber._initial_prompt = "Rota"
    context = SimpleNamespace(tone="technical")
    try:
        assert engine.transcribe(transcriber, np.ones(16), context, keep_running) == (
            "1:fast:Rota:technical",
            "local",
        )
        pid = engine._process.pid
        assert engine.transcribe(transcriber, np.ones(16), context, keep_running)[0].startswith(
            "2:fast:"
        )
        transcriber.transcription_quality = "high"
        assert engine.transcribe(transcriber, np.ones(16), context, keep_running)[0].startswith(
            "1:high:"
        )
        assert engine._process.pid == pid
    finally:
        engine.close()


def test_cancellation_breaks_large_send_to_child_that_never_receives():
    ready = mp.get_context("spawn").Event()
    engine = InferenceProcess(target=partial(stall_before_receive, ready=ready))
    stall_at = [None]

    def check_cancelled():
        if ready.is_set():
            if stall_at[0] is None:
                stall_at[0] = time.monotonic()
            elif time.monotonic() - stall_at[0] > 0.2:
                raise RuntimeError("processing cancelled")

    try:
        with pytest.raises(RuntimeError, match="cancelled"):
            engine.call("asr", {}, b"x" * (4 * 1024 * 1024), check_cancelled, timeout=10)
        assert ready.is_set()
        assert time.monotonic() - stall_at[0] < 4
        assert engine._process is None and engine._io_thread is None
        engine._target = fake_engine
        assert (
            engine.call("echo", {}, "usable again", keep_running, timeout=10)[1] == "usable again"
        )
    finally:
        engine.close()


def test_actual_child_rewrite_roundtrip_preserves_mode_and_parent_dictionary(tmp_path, monkeypatch):
    from ai.ai_processor import AIProcessor

    monkeypatch.setenv("APPDATA", str(tmp_path))
    engine = InferenceProcess()
    ai = AIProcessor(writing_mode="raw")
    original = dict(ai.personal_dict._terms)
    try:
        assert (
            engine.rewrite(ai, "keep these exact words", keep_running, writing_mode="raw")
            == "keep these exact words"
        )
        assert ai.personal_dict._terms == original
        assert engine._process.is_alive()
    finally:
        engine.close()


@pytest.mark.parametrize("failure", ["cancel", "deadline", "crash", "stale"])
def test_real_spawn_reuses_child_then_reaps_failed_child_and_recovers(failure):
    engine = InferenceProcess(target=fake_engine)
    try:
        pid, text = engine.call("echo", {}, "first", keep_running, timeout=10)
        assert text == "first"
        assert engine.call("echo", {}, "second", keep_running)[0] == pid
        start = time.monotonic()

        def cancelled():
            if time.monotonic() - start >= 0.2:
                raise RuntimeError("processing cancelled")

        with pytest.raises((RuntimeError, TimeoutError, EOFError, BrokenPipeError)):
            engine.call(
                "hang" if failure in ("cancel", "deadline") else failure,
                {},
                None,
                cancelled if failure == "cancel" else keep_running,
                timeout=0.2 if failure == "deadline" else 10,
            )
        assert time.monotonic() - start < 4
        assert engine._process is None
        new_pid, _ = engine.call("echo", {}, "restarted", keep_running, timeout=10)
        assert new_pid != pid
    finally:
        engine.close()
    assert engine._connection is None


class SyntheticInference(InferenceProcess):
    hang_after_first = True

    def transcribe(self, transcriber, audio, context, check_cancelled):
        operation = "hang" if audio[0] > 16 and self.hang_after_first else "echo"
        _, text = self.call(operation, {}, str(int(audio[0])), check_cancelled)
        return text, "synthetic"


def test_hung_asr_cancellation_preserves_checkpoint_and_next_retry_works(tmp_path, monkeypatch):
    engine = SyntheticInference(target=fake_engine)
    engine.call("echo", {}, "warm", keep_running, timeout=10)
    transcriber = AudioTranscriber()
    monkeypatch.setattr("audio.transcriber._MAX_CHUNK_S", 0.001)
    monkeypatch.setattr(transcriber, "_find_split_point", lambda data, target: target)
    store = DictationRecoveryStore(tmp_path / "recovery.db")
    session = RecordingSession(id="original")
    session.app_context = SimpleNamespace(
        app_name="Notepad", process_name="notepad.exe", tone="neutral", category="editor"
    )
    session.audio_queue.put(np.arange(1, 41, dtype=np.float32))
    session.audio_queue.put(None)
    worker = ProcessorThread(session, transcriber, recovery_store=store, inference_process=engine)
    results, errors = [], []
    worker.completed.connect(lambda *args: results.append(args))
    worker.error.connect(lambda *args: errors.append(args))
    start = time.monotonic()
    monkeypatch.setattr(worker, "isInterruptionRequested", lambda: time.monotonic() - start > 0.25)
    try:
        worker.run()
        assert not results and errors[0][-1] == "FAIL_CANCELLED"
        assert engine._process is None
        assert store.load("original")[2]["next_sample"] == 16
        assert store.list_entries()[0]["text"] == "1"
        engine.hang_after_first = False
        retry = ProcessorThread(
            RecordingSession(id="retry"),
            transcriber,
            recovery_store=store,
            retry_id="original",
            inference_process=engine,
        )
        retry.session.app_context = session.app_context
        retry.completed.connect(lambda *args: results.append(args))
        retry.run()
        assert results[0][1] == "1 17 33"
        assert DictationRecoveryStore(store.path).list_entries()[0]["status"] == "ready"
    finally:
        engine.close()


def test_cancel_during_ai_does_not_fall_back_and_complete(tmp_path):
    session = RecordingSession(id="ai-cancel")
    session.app_context = SimpleNamespace(
        app_name="Notepad", process_name="notepad.exe", tone="neutral", category="editor"
    )
    session.audio_queue.put(np.ones(16, dtype=np.float32))
    session.audio_queue.put(None)
    transcriber = Mock()
    transcriber.transcribe_array_with_backend.return_value = ("keep my words", "groq")
    inference = Mock()
    cancelled = [False]

    def cancel(*args, **kwargs):
        cancelled[0] = True
        raise RuntimeError("processing cancelled")

    inference.rewrite.side_effect = cancel
    store = DictationRecoveryStore(tmp_path / "recovery.db")
    worker = ProcessorThread(
        session, transcriber, Mock(), recovery_store=store, inference_process=inference
    )
    worker.isInterruptionRequested = lambda: cancelled[0]
    completed, errors = [], []
    worker.completed.connect(lambda *args: completed.append(args))
    worker.error.connect(lambda *args: errors.append(args))
    worker.run()
    assert not completed and errors[0][-1] == "FAIL_CANCELLED"
    assert store.list_entries()[0]["status"] == "pending"


def test_prepare_warms_vad_and_ai_in_child_process(tmp_path, monkeypatch):
    from ai.ai_processor import AIProcessor

    monkeypatch.setenv("APPDATA", str(tmp_path))
    engine = InferenceProcess()
    transcriber = AudioTranscriber()
    transcriber._groq_api_key = "test-offline-safe-key"
    transcriber._use_groq = True
    ai = AIProcessor(writing_mode="raw", ai_provider="auto")
    ai._groq_api_key = ""
    ai._gemini_api_key = ""
    try:
        # Prepare with ai object warms child process cleanly even when local weights are absent
        local_ready = engine.prepare(transcriber, keep_running, ai=ai)
        assert isinstance(local_ready, bool)
        assert engine.rewrite(ai, "kept raw", keep_running, writing_mode="raw") == "kept raw"
        assert engine._process.is_alive()
    finally:
        engine.close()
