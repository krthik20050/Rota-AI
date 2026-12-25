from types import SimpleNamespace

from ai.personal_dictionary import PersonalDictionary
from audio.transcriber import AudioTranscriber


def test_recurring_spellings_survive_restarts(tmp_path):
    path = str(tmp_path / "terms.json")
    for _ in range(3):
        words = PersonalDictionary(path)
        assert not words.recognition_terms()
        words.learn_from_text("Please send the draft to Nandini.")
    words = PersonalDictionary(path)
    assert "Nandini" in words.recognition_terms()
    words.remove_term("Nandini")
    assert "Nandini" not in PersonalDictionary(path).recognition_terms()


def test_manual_hints_are_bounded(tmp_path):
    words = PersonalDictionary(str(tmp_path / "terms.json"))
    for term in ["secret@example.org", "folder/file", "API_KEY", "012345", "a" * 30]:
        words.add_term(term)
    assert not words.recognition_terms()
    for term in "Kochi Bengaluru Chennai Pune Mysore Jaipur Delhi Agra Mumbai".split():
        words.add_term(term)
    assert len(words.recognition_terms()) == 8


def test_cloud_opt_in_custom_prompts_and_echo():
    asr = AudioTranscriber.__new__(AudioTranscriber)
    asr._initial_prompt = ""
    asr.speech_language = "en"
    context = SimpleNamespace(spelling_terms=["Ananya"])
    assert asr._with_spellings("base", context, cloud=True) == "base"
    hint = asr._with_spellings("", context, cloud=False)
    assert "Ananya" in hint
    assert asr._checked_text("Ananya", hint) == "Ananya"
    assert asr._checked_text(hint, hint) == ""
    context.cloud_spelling_hints = True
    assert "Ananya" in asr._with_spellings("", context, cloud=True)
    asr.speech_language = "ta"
    assert not asr._with_spellings("", context, cloud=False)
    asr.speech_language = "en"
    asr._initial_prompt = "custom"
    assert asr._with_spellings("custom", context, cloud=True) == "custom"


def test_groq_request_keeps_browser_context_and_respects_consent():
    from unittest.mock import Mock

    import numpy as np

    asr = AudioTranscriber.__new__(AudioTranscriber)
    asr._initial_prompt = ""
    asr.speech_language = "en"
    asr._get_groq_client = Mock()
    create = asr._get_groq_client.return_value.audio.transcriptions.create
    create.return_value = "Meet me in Kochi."
    context = SimpleNamespace(process_name="brave.exe", spelling_terms=["Kochi", "Nandini"])
    audio = np.zeros(16000, dtype=np.float32)
    asr._transcribe_groq(audio, context)
    assert "text box" in create.call_args.kwargs["prompt"]
    assert "Kochi" not in create.call_args.kwargs["prompt"]
    context.cloud_spelling_hints = True
    asr._transcribe_groq(audio, context)
    assert "text box" in create.call_args.kwargs["prompt"]
    assert "Kochi, Nandini" in create.call_args.kwargs["prompt"]
