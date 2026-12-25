"""Deterministic pipeline regressions: no microphone, network, or model download."""

from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from app import processor_thread
from app.processor_thread import ProcessorThread
from audio.recording_session import RecordingSession
from audio.transcriber import AudioTranscriber


def make_worker(chunks, *, ai=None):
    session = RecordingSession(id="finalization-test")
    session.app_context = SimpleNamespace(
        app_name="Notepad", process_name="notepad.exe", tone="neutral", category="editor"
    )
    for chunk in chunks:
        session.audio_queue.put(chunk)
    session.audio_queue.put(None)
    transcriber = Mock()
    transcriber.transcribe_array_with_backend.return_value = ("hello from my microphone", "groq")
    worker = ProcessorThread(session, transcriber, ai)
    results, errors = [], []
    worker.completed.connect(lambda *args: results.append(args))
    worker.error.connect(lambda *args: errors.append(args))
    return worker, transcriber, results, errors


@pytest.mark.parametrize("seconds", [1, 8])
def test_full_context_is_decoded_once_without_local_preview(seconds):
    # A speech/pause/speech pattern used to trigger local plus fragment ASR.
    audio = np.ones(seconds * 16000, dtype=np.float32) * 0.1
    audio[4000:12000] = 0
    chunks = list(np.array_split(audio, max(1, len(audio) // 1024)))
    worker, transcriber, results, errors = make_worker(chunks)
    worker.run()
    assert not errors
    assert len(results) == 1
    transcriber.transcribe_array_with_backend.assert_called_once()
    np.testing.assert_array_equal(
        transcriber.transcribe_array_with_backend.call_args.args[0], audio
    )
    transcriber.transcribe_array_local_fast.assert_not_called()
    transcriber.transcribe_array.assert_not_called()
    assert results[0][-1] == "groq"
    assert worker.stream_buffer_samples == 0


def test_capture_duration_is_excluded_from_asr_timer(monkeypatch):
    worker, transcriber, results, errors = make_worker([])
    clock = [0.0]
    monkeypatch.setattr(processor_thread.time, "perf_counter", lambda: clock[0])

    def capture():
        clock[0] = 40.0
        yield np.ones(16000, dtype=np.float32) * 0.1
        clock[0] = 60.0

    def recognize(*args, **kwargs):
        clock[0] += 0.25
        return "test words", "local"

    worker.session.iter_chunks = capture
    transcriber.transcribe_array_with_backend.side_effect = recognize
    worker.run()
    assert not errors
    assert results[0][4] == pytest.approx(0.25)
    assert results[0][-1] == "local"


def test_silence_makes_no_model_request():
    worker, transcriber, results, errors = make_worker([np.zeros(16000, dtype=np.float32)])
    worker.run()
    assert not errors
    assert results[0][0] == ""
    transcriber.transcribe_array_with_backend.assert_not_called()
    transcriber.transcribe_array_local_fast.assert_not_called()


def test_final_asr_failure_is_reported_not_empty_success():
    worker, transcriber, results, errors = make_worker([np.ones(16000, dtype=np.float32)])
    transcriber.transcribe_array_with_backend.side_effect = RuntimeError("model failed")
    worker.run()
    assert not results
    assert errors[0][0] == "model failed"


def test_cancellation_after_asr_prevents_rewrite_and_delivery(monkeypatch):
    ai = Mock()
    worker, transcriber, results, errors = make_worker([np.ones(16000, dtype=np.float32)], ai=ai)
    cancelled = [False]
    monkeypatch.setattr(worker, "isInterruptionRequested", lambda: cancelled[0])

    def recognize(*args, **kwargs):
        cancelled[0] = True
        return "words should not be delivered", "groq"

    transcriber.transcribe_array_with_backend.side_effect = recognize
    worker.run()
    assert not results
    assert errors[0][-1] == "FAIL_CANCELLED"
    ai.process_text.assert_not_called()


def test_session_rewrite_settings_are_passed_per_call():
    ai = Mock()
    ai.process_text.return_value = "Clean words."
    worker, _, results, errors = make_worker([np.ones(16000, dtype=np.float32)], ai=ai)
    worker.session.writing_mode = "clean"
    worker.session.ai_provider = "gemini"
    worker.run()
    assert not errors
    assert results[0][1] == "Clean words."
    assert ai.process_text.call_args.kwargs["writing_mode"] == "clean"
    assert ai.process_text.call_args.kwargs["ai_provider"] == "gemini"


def test_long_audio_chunking_preserves_all_samples_and_backend_metadata(monkeypatch):
    # Exercise actual chunk orchestration with synthetic provider responses.
    transcriber = AudioTranscriber()
    audio = np.arange(120 * 16000, dtype=np.float32)
    segments = []

    def recognize(segment, app_context=None):
        segments.append(segment.copy())
        return f"part{len(segments)}", "groq" if len(segments) == 1 else "local"

    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", recognize)
    monkeypatch.setattr(transcriber, "_find_split_point", lambda data, target: target)
    text, backend = transcriber.transcribe_array_with_backend(audio)
    assert text == "part1 part2 part3"
    assert backend == "groq+local"
    assert max(map(len, segments)) <= 55 * 16000
    np.testing.assert_array_equal(np.concatenate(segments), audio)


def test_actual_silence_boundary_split_has_no_sample_gaps_or_overlap(monkeypatch):
    transcriber = AudioTranscriber()
    audio = np.ones(120 * 16000, dtype=np.float32) * 0.1
    audio[53 * 16000 : 54 * 16000] = 0
    audio[106 * 16000 : 107 * 16000] = 0
    segments = []

    def recognize(segment, app_context=None):
        segments.append(segment.copy())
        return "words", "groq"

    monkeypatch.setattr(transcriber, "_transcribe_with_fallback", recognize)
    transcriber.transcribe_array_with_backend(audio)
    assert len(segments) == 3
    assert len(segments[0]) == 53 * 16000
    np.testing.assert_array_equal(np.concatenate(segments), audio)


def test_prompt_editor_uses_cleanup_without_sending_existing_conversation():
    ai = Mock()
    ai.process_text.return_value = "Hello from my microphone."
    worker, _, results, errors = make_worker([np.ones(16000)], ai=ai)
    worker.session.app_context.category = "prompt"
    worker.session.field_text = "Existing conversation"
    worker.run()
    assert not errors
    assert results[0][1] == "Hello from my microphone."
    assert ai.process_text.call_args.kwargs["field_text"] == ""


def test_room_noise_never_reaches_recognition(monkeypatch):
    transcriber = AudioTranscriber()
    transcriber._groq_api_key = "test"
    transcriber._use_groq = True
    provider = Mock(return_value="Transcribe with proper punctuation.")
    monkeypatch.setattr(transcriber, "_transcribe_groq", provider)
    noise = np.random.default_rng(1).normal(0, 0.001, 32000).astype(np.float32)
    text, _ = transcriber.transcribe_array_with_backend(noise)
    assert text == ""
    provider.assert_not_called()


@pytest.mark.parametrize("failure", [False, True])
def test_streaming_starts_before_stop_and_reuses_only_successful_audio(failure):
    from threading import Event

    started = Event()
    worker, _, results, errors = make_worker([])
    worker.transcriber = AudioTranscriber()
    calls = []
    prefix = np.r_[np.full(48000, 0.1), np.zeros(8192)].astype("float32")
    tail = np.full(16000, 0.05, dtype="float32")

    def recognize(audio, context):
        calls.append(audio.copy())
        started.set()
        if len(calls) == 1:
            if failure:
                raise RuntimeError("temporary failure")
            return "First part.", "groq"
        return ("First part. Last part." if failure else "Last part."), "local"

    def capture():
        for start in range(0, len(prefix), 1024):
            yield prefix[start : start + 1024]
        assert started.wait(1), "no recognition while recording"
        yield tail

    worker.session.iter_chunks = capture
    worker.transcriber._transcribe_with_fallback = recognize
    worker.run()
    assert not errors
    assert results[0][0] == "First part. Last part."
    assert len(calls) == 2
    np.testing.assert_array_equal(
        calls[1] if failure else np.concatenate(calls), np.r_[prefix, tail]
    )


def test_streaming_adapts_to_mic_noise_floor_and_emits_partial():
    from threading import Event

    started = Event()
    worker, _, results, errors = make_worker([])
    worker.transcriber = AudioTranscriber()
    partials = []
    worker.partial.connect(lambda txt, cid: partials.append((txt, cid)))
    rng = np.random.default_rng(42)
    # Realistic speech (~0.04 RMS) followed by room noise (~0.006 RMS, not digital zero)
    prefix = np.r_[
        rng.normal(0, 0.04, 32000),
        rng.normal(0, 0.006, 6144),
    ].astype("float32")
    tail = rng.normal(0, 0.04, 16000).astype("float32")

    calls = []

    def recognize(audio, context):
        calls.append(len(audio))
        started.set()
        if len(calls) == 1:
            return "I need to buy these things for my sister.", "groq"
        return "A red scarf, a notebook, and shoes.", "groq"

    def capture():
        for start in range(0, len(prefix), 1024):
            yield prefix[start : start + 1024]
        assert started.wait(1), "streaming did not trigger over realistic noise floor"
        yield tail

    worker.session.iter_chunks = capture
    worker.transcriber._transcribe_with_fallback = recognize
    worker.run()
    assert not errors
    assert (
        results[0][0]
        == "I need to buy these things for my sister. A red scarf, a notebook, and shoes."
    )
    assert len(calls) == 2
    assert partials and "sister" in partials[0][0]


def test_streaming_skips_silent_prefix_without_disabling_next_phrase():
    from audio.live_segments import LiveSegments

    calls = []

    def recognize(audio):
        calls.append(len(audio))
        if len(calls) == 1:
            return "", "silence"
        return "Second phrase recognized.", "groq"

    stream = LiveSegments(recognize, lambda: None, Mock())
    # Feed ~1.6s speech-like energy followed by pause -> mock returns "silence"
    speech = np.full(1024, 0.05, dtype=np.float32)
    quiet = np.zeros(1024, dtype=np.float32)
    chunks = []
    total = 0
    for _ in range(25):
        chunks.append(speech)
        total += 1024
        stream.feed(chunks, total)
    for _ in range(5):
        chunks.append(quiet)
        total += 1024
        stream.feed(chunks, total)
    stream.collect()
    assert not stream.disabled
    # A 192 ms gap inside a shopping list must not split a short phrase.
    assert stream.progress["next_sample"] == 30720
    # Feed second phrase -> still active and recognizes
    for _ in range(25):
        chunks.append(speech)
        total += 1024
        stream.feed(chunks, total)
    for _ in range(5):
        chunks.append(quiet)
        total += 1024
        stream.feed(chunks, total)
    stream.collect()
    stream.close()
    assert stream.progress["texts"] == ["Second phrase recognized."]


def test_streaming_disabled_preserves_one_call_through_pauses():
    worker, transcriber, results, errors = make_worker(
        [np.full(48000, 0.1), np.zeros(8192), np.full(48000, 0.1)]
    )
    worker.live_transcription_enabled = False
    worker.run()
    assert results and not errors
    transcriber.transcribe_array_with_backend.assert_called_once()


def test_cleanup_timeout_delivers_local_list():
    ai = Mock()
    ai.process_text.side_effect = TimeoutError("late")
    worker, transcriber, results, errors = make_worker([np.full(16000, 0.1)], ai=ai)
    worker.session.writing_mode = "clean"
    transcriber.transcribe_array_with_backend.return_value = (
        "For the weekend trip, please pack a rain jacket, two water bottles, and the train tickets.",
        "local",
    )
    worker.run()
    assert not errors
    assert results[0][1].count("• ") == 3
    assert results[0][6]


def test_local_list_followed_by_request():
    from ai.text_utils import _format_explicit_list

    text = "I need to buy these things for my sister. A scarf, earrings, and a diary. Can you help?"
    assert _format_explicit_list(text) == (
        "I need to buy these things for my sister:\n• A scarf\n• earrings\n• a diary\n\nCan you help?"
    )
    assert _format_explicit_list("Please buy rice and beans.") == "Please buy rice and beans."
    assert (
        _format_explicit_list("We walked, talked, and laughed.")
        == "We walked, talked, and laughed."
    )


def test_stream_cleanup_only_reuses_exact_finished_prefix():
    from concurrent.futures import Future

    from ai.live_cleanup import LiveCleanup

    text = "The west wing will reopen after the final inspection. We have replaced the lights and repainted the hall. Several boxes still need to be moved from the entrance. The doors should stay locked until the safety team arrives. Make sure the new signs are easy to see from the main road. Call the caretaker for the key to the storage room."
    text = text.strip()
    done = Future()
    done.set_result(text)
    preview = LiveCleanup(Mock(), "groq", None)
    preview.close()
    preview.pool = Mock()
    preview.pool.submit.return_value = done
    preview.offer("Could you")
    preview.pool.submit.assert_not_called()
    preview.offer(text)
    preview.offer(text + " The crew is ready.")
    preview.pool.submit.assert_called_once()
    assert preview.split(text + " Are the doors locked?") == (text, "Are the doors locked?")
    assert preview.split("Correction. " + text) == ("", "Correction. " + text)
    preview.close()


def test_stream_preview_never_waits_for_network():
    from concurrent.futures import Future

    from ai.live_cleanup import LiveCleanup

    preview = LiveCleanup(Mock(), "gemini", None)
    preview.pending = Future()
    preview.prefix = "The windows are open."
    assert preview.split(preview.prefix) == ("", preview.prefix)
    preview.close()


@pytest.mark.parametrize("enabled", [True, False])
def test_long_dictation_only_rewrites_unfinished_tail_when_opted_in(monkeypatch, enabled):
    from concurrent.futures import Future

    from ai import live_cleanup
    from audio.live_segments import LiveSegments

    first = (
        "The team finished the landing page and updated all the screenshots before lunch. "
        "We still have to check the download links on each platform before the launch. "
        "Please ask someone who has never installed the app to try the setup wizard. "
        "I want to know whether the microphone check is clear and whether the keyboard shortcut is easy to find."
    )
    tail = "can you send the results tonight"
    ai = Mock()
    ai._backend_for.return_value = "gemini"
    ai.process_text.side_effect = lambda text, **_: text.replace(
        tail, "Can you send the results tonight?"
    )
    worker, transcriber, results, errors = make_worker([np.ones(16000)], ai=ai)
    transcriber.transcribe_array_with_backend.return_value = (first + " " + tail, "local")
    worker.session.live_cleanup_enabled = enabled
    worker.session.writing_mode = "clean"
    worker.session.ai_provider = "gemini"
    monkeypatch.setattr(LiveSegments, "feed", lambda self, *_: self.on_progress(first))
    done = Future()
    done.set_result(first)
    pool = Mock()
    pool.submit.return_value = done
    monkeypatch.setattr(live_cleanup, "ThreadPoolExecutor", lambda **kw: pool)
    worker.run()
    assert not errors
    assert pool.submit.call_count == int(enabled)
    assert ai.process_text.call_args.args[0] == (tail if enabled else first + " " + tail)
    assert (
        results[0][1] == first + ("\n\n" if enabled else " ") + "Can you send the results tonight?"
    )
