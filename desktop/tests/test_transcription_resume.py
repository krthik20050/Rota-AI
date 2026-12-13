from unittest.mock import Mock

import numpy as np
import pytest

from audio.transcriber import AudioTranscriber


@pytest.fixture
def subject(monkeypatch):
    transcriber = AudioTranscriber()
    monkeypatch.setattr("audio.transcriber._MAX_CHUNK_S", 0.001)
    monkeypatch.setattr(transcriber, "_find_split_point", lambda audio, target: target)
    return transcriber


def test_failed_middle_segment_resumes_exact_remaining_samples(subject, monkeypatch):
    audio = np.arange(1, 41, dtype=np.float32)
    progress = {}
    calls = []
    fail = [True]

    def recognize(segment, context=None):
        calls.append(segment.copy())
        if segment[0] == 17 and fail[0]:
            raise RuntimeError("network down")
        return str(int(segment[0])), "groq"

    monkeypatch.setattr(subject, "_transcribe_with_fallback", recognize)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="network down"):
            subject.transcribe_array_with_backend(audio, progress=progress)
        assert progress == {"next_sample": 16, "texts": ["1"], "backends": ["groq"]}
    fail[0] = False
    assert subject.transcribe_array_with_backend(audio, progress=progress) == ("1 17 33", "groq")
    assert [int(segment[0]) for segment in calls] == [1, 17, 17, 17, 33]
    np.testing.assert_array_equal(np.concatenate([calls[0], *calls[-2:]]), audio)
    count = len(calls)
    assert subject.transcribe_array_with_backend(audio, progress=progress)[0] == "1 17 33"
    assert len(calls) == count


def test_failed_checkpoint_does_not_advance_progress(subject, monkeypatch):
    progress = {}
    asr = Mock(return_value=("words", "local"))
    monkeypatch.setattr(subject, "_transcribe_with_fallback", asr)
    checkpoint = Mock(side_effect=OSError("disk full"))
    with pytest.raises(OSError, match="disk full"):
        subject.transcribe_array_with_backend(np.ones(8), progress=progress, checkpoint=checkpoint)
    assert progress == {}
    assert checkpoint.call_args.args[0]["next_sample"] == 8
    subject.transcribe_array_with_backend(np.ones(8), progress=progress)
    assert asr.call_count == 2


def test_empty_quiet_speech_result_is_not_acknowledged(subject, monkeypatch):
    monkeypatch.setattr(subject, "_transcribe_with_fallback", Mock(return_value=("  ", "groq")))
    progress = {}
    with pytest.raises(RuntimeError, match="non-silent"):
        subject.transcribe_array_with_backend(np.ones(8) * 0.00001, progress=progress)
    assert progress == {}


def test_digital_silence_advances_without_provider(subject, monkeypatch):
    asr = Mock(side_effect=AssertionError("silence reached ASR"))
    monkeypatch.setattr(subject, "_transcribe_with_fallback", asr)
    progress = {}
    checkpoint = Mock()
    assert subject.transcribe_array_with_backend(
        np.zeros(40), progress=progress, checkpoint=checkpoint
    ) == ("", "")
    assert progress == {"next_sample": 40, "texts": [], "backends": []}
    assert checkpoint.call_count == 3


@pytest.mark.parametrize(
    "progress",
    [
        {"next_sample": -1},
        {"next_sample": 9},
        {"next_sample": True},
        {"next_sample": 0.5},
        {"texts": "bad"},
        {"backends": [1]},
        {"next_sample": 0, "texts": ["would duplicate"]},
    ],
)
def test_invalid_progress_rejected_before_asr(subject, monkeypatch, progress):
    asr = Mock()
    monkeypatch.setattr(subject, "_transcribe_with_fallback", asr)
    with pytest.raises(ValueError, match="Invalid transcription progress"):
        subject.transcribe_array_with_backend(np.ones(8), progress=progress)
    asr.assert_not_called()


def test_short_recording_still_uses_one_call(subject, monkeypatch):
    asr = Mock(return_value=("short", "groq"))
    monkeypatch.setattr(subject, "_transcribe_with_fallback", asr)
    assert subject.transcribe_array_with_backend(np.ones(8)) == ("short", "groq")
    asr.assert_called_once()
