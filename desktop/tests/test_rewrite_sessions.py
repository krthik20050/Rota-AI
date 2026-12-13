"""Regression semantics for stable rewrite routing and isolated app preferences."""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ai.ai_processor import AIProcessor
from app.processing_pipeline_mixin import ProcessingPipelineMixin
from audio.recording_session import RecordingSession


@pytest.fixture
def processor(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr("ai.ai_processor.PersonalDictionary", Mock)
    proc = AIProcessor()
    proc._get_style_profile = Mock(return_value=Mock())
    proc._get_style_profile.return_value.to_prompt_injection.return_value = ""
    proc.personal_dict.get_terms.return_value = []
    proc._gemini_call = Mock(return_value="Please send the notes after our meeting.")
    proc._groq_call = Mock(return_value="Please send the notes after our meeting.")
    proc._ollama_process = Mock(return_value=None)
    monkeypatch.setattr("ai.ai_processor._gemini_rate_limiter.acquire", lambda: (True, 0))
    monkeypatch.setattr("ai.ai_processor._groq_rate_limiter.acquire", lambda: (True, 0))
    return proc


def test_success_keeps_preferred_primary_on_every_call(processor):
    for _ in range(4):
        processor._cloud_cascade("text", "prompt", "clean", "cid")
    assert [call.args[0] for call in processor._gemini_call.call_args_list] == [
        "gemini-flash-latest"
    ] * 4
    processor._groq_call.assert_not_called()


def test_failure_falls_back_without_changing_next_primary(processor):
    processor._gemini_call.side_effect = [None, "primary recovered"]
    assert processor._cloud_cascade("text", "prompt", "clean", "cid") is not None
    processor._groq_call.assert_called_once()
    assert processor._cloud_cascade("text", "prompt", "clean", "cid") == "primary recovered"


def test_only_two_actual_cloud_attempts_and_no_implicit_local_probe(processor):
    processor._gemini_call.return_value = None
    processor._groq_call.return_value = None
    result = processor.process_text("Please send the notes after our meeting.")
    assert result
    assert processor._gemini_call.call_count + processor._groq_call.call_count == 2
    processor._ollama_process.assert_not_called()


def test_cooldown_and_denied_quota_skip_network_calls(processor, monkeypatch):
    processor._mark_cooldown("gemini-flash-latest")
    monkeypatch.setattr("ai.ai_processor._gemini_rate_limiter.acquire", lambda: (False, 60))
    processor._groq_call.return_value = None
    processor._cloud_cascade("text", "prompt", "clean", "cid")
    processor._gemini_call.assert_not_called()
    assert processor._groq_call.call_count == 2


def test_provider_and_mode_overrides_do_not_leak(processor):
    text = "Please send the notes after our meeting."
    assert processor.process_text(text, writing_mode="raw", ai_provider="groq") == text
    processor._groq_call.assert_not_called()
    processor.process_text(text, ai_provider="groq")
    processor._groq_call.assert_called_once()
    processor._gemini_call.assert_not_called()
    processor.process_text(text)
    processor._gemini_call.assert_called_once()
    assert processor.ai_provider == "gemini"
    assert processor.writing_mode == "clean"


def test_structure_pass_keeps_session_provider(processor, monkeypatch):
    monkeypatch.setattr("ai.ai_processor.should_run_structure_pass", lambda text: True)
    processor.process_text("Please send the notes after our meeting.", ai_provider="groq")
    assert processor._groq_call.call_count == 2
    processor._gemini_call.assert_not_called()


def test_explicit_local_provider_never_sends_structure_pass_to_cloud(processor, monkeypatch):
    monkeypatch.setattr("ai.ai_processor.should_run_structure_pass", lambda text: True)
    processor._ollama_process.return_value = "Please send the notes after our meeting."
    processor.process_text("Please send the notes after our meeting.", ai_provider="ollama")
    assert processor._ollama_process.call_count == 2
    processor._groq_call.assert_not_called()
    processor._gemini_call.assert_not_called()


def test_groq_sdk_does_not_add_hidden_retry_attempts(processor, monkeypatch):
    factory = Mock()
    monkeypatch.setattr("ai.ai_processor.Groq", factory)
    processor._get_groq_client()
    factory.assert_called_once_with(api_key="test-key", max_retries=0)


def test_app_preferences_are_captured_before_worker_start(monkeypatch):
    config = {
        "ai_enabled": True,
        "writing_mode": "clean",
        "ai_provider": "gemini",
        "per_app_config": {"editor.exe": {"writing_mode": "raw", "ai_provider": "groq"}},
    }
    worker = Mock()
    factory = Mock(return_value=worker)
    monkeypatch.setattr("app.processing_pipeline_mixin.ProcessorThread", factory)
    shared = SimpleNamespace(writing_mode="clean", ai_provider="gemini")
    app = SimpleNamespace(
        _processor_thread_lock=threading.Lock(),
        _processor_thread=None,
        ai_processor=shared,
        config=config,
        transcriber=Mock(),
        on_partial_transcription=Mock(),
        on_processing_finished=Mock(),
        on_processing_error=Mock(),
        _cleanup_processor_thread=Mock(),
    )
    first = SimpleNamespace(id="first", app_context=SimpleNamespace(process_name="editor.exe"))
    worker.start.side_effect = lambda: (
        (first.writing_mode == "raw" and first.ai_provider == "groq")
        or pytest.fail("preferences were not resolved before worker start")
    )
    ProcessingPipelineMixin._start_streaming_processor(app, first)
    config["per_app_config"]["editor.exe"]["writing_mode"] = "email"
    assert first.writing_mode == "raw"
    app._processor_thread = None
    worker.start.side_effect = None
    second = SimpleNamespace(id="second", app_context=None)
    ProcessingPipelineMixin._start_streaming_processor(app, second)
    assert (second.writing_mode, second.ai_provider) == ("clean", "gemini")
    assert (shared.writing_mode, shared.ai_provider) == ("clean", "gemini")


@pytest.mark.parametrize("internal", [False, True])
def test_paste_status_and_clipboard_callback_match_actual_destination(monkeypatch, internal):
    callbacks = []
    monkeypatch.setattr(
        "app.processing_pipeline_mixin.QTimer.singleShot",
        lambda delay, callback: callbacks.append((delay, callback)),
    )
    monkeypatch.setattr("app.processing_pipeline_mixin.threading.Thread", Mock())
    session = RecordingSession(id="delivery")
    app = Mock()
    app._processing_session_id = session.id
    app._sessions = {session.id: session}
    app._practice_session_id = None
    app._hub_session_id = session.id if internal else None
    app._last_recording_seconds = 2
    app._handle_voice_edit_command.return_value = (False, False, "")
    app.snippets.expand.side_effect = lambda text: text
    app.snippets.cursor_marker.return_value = "__CURSOR_MARKER__"
    app.injector.inject.return_value = (True, "Paste shortcut sent")
    app.injector.last_delivery_status = "attempted"
    app.injector.clipboard_restore_token = 10
    app.injector.clipboard_restore_delay_ms = 1234
    ProcessingPipelineMixin.on_processing_finished(
        app, "raw words", "Clean words.", False, session.id, 0.1, 0.1, False, "groq"
    )
    app.overlay.show_success.assert_called_once_with("Inserted" if internal else "Sent")
    restores = [callback for delay, callback in callbacks if delay == 1234]
    if internal:
        assert not restores
        app.injector.inject.assert_not_called()
    else:
        assert len(restores) == 1
        app.injector.clipboard_restore_token = 11
        restores[0]()
        app.injector.restore_clipboard.assert_called_once_with(10)


def test_failed_snippet_recovery_preserves_full_expansion(monkeypatch):
    monkeypatch.setattr("app.processing_pipeline_mixin.QTimer.singleShot", lambda *args: None)
    monkeypatch.setattr("app.processing_pipeline_mixin.threading.Thread", Mock())
    monkeypatch.setattr("pyperclip.copy", Mock())
    session = RecordingSession(id="snippet-failure")
    app = Mock()
    app._processing_session_id = session.id
    app._sessions = {session.id: session}
    app._practice_session_id = None
    app._hub_session_id = None
    app._last_recording_seconds = 2
    app._handle_voice_edit_command.return_value = (False, False, "")
    app.snippets.expand.return_value = "Hello __CURSOR_MARKER__Kind regards."
    app.snippets.cursor_marker.return_value = "__CURSOR_MARKER__"
    app.injector.inject.return_value = (False, "Target unavailable")
    ProcessingPipelineMixin.on_processing_finished(
        app, "signature", "signature", False, session.id, 0.1, 0.1, False, "groq"
    )
    assert app._latest_delivery_text == "Hello Kind regards."
    assert app.injector.inject.call_args.args[0] == "Hello Kind regards."
    app.overlay.show_error.assert_called_once_with("Couldn't paste · Copy")


def test_auto_uses_fast_cleanup_and_flash_lite_fallback(processor):
    processor._groq_call.return_value = None
    result = processor._cloud_cascade("text", "prompt", "clean", "cid", ai_provider="auto")
    assert result == processor._gemini_call.return_value
    assert processor._groq_call.call_args.args[0] == "qwen/qwen3.8-27b"
    assert processor._gemini_call.call_args.args[0] == "gemini-flash-lite-latest"


def test_clear_ordinals_use_single_cleanup_call(processor):
    processor._groq_call.return_value = "First, open the file. Second, check the totals."
    result = processor.process_text(processor._groq_call.return_value, ai_provider="groq")
    assert result == "1. Open the file.\n2. Check the totals."
    assert processor._groq_call.call_count == 1


def test_short_cleanup_prompt_is_compact_and_protected(processor):
    processor.process_text("Please send the notes after our meeting.", ai_provider="groq")
    prompt = processor._groq_call.call_args.args[2]
    assert "ANTI-HALLUCINATION" in prompt
    assert len(prompt) < 2000


def test_long_clean_dictation_has_paragraphs_without_another_request(processor):
    raw = (
        "The museum will open the new exhibition on Friday morning. "
        "Visitors who booked online should collect their badges at the entrance. "
        "The first group will start in the upstairs gallery before moving downstairs. "
        "Please keep the old maps available until the new signs arrive from the printer. "
        "On a separate note, the workshop registration page still needs a link to the timetable. "
        "Could you check that the link works on a phone before sharing it with everyone? "
        "The volunteers can then forward it to the families who asked for more information."
    )
    processor._groq_call.return_value = raw
    result = processor.process_text(raw, ai_provider="groq", persist_learning=False)
    assert "\n\nOn a separate note" in result
    assert result.split() == raw.split()
    processor._groq_call.assert_called_once()


def test_long_plain_text_fallback_keeps_lists_and_abbreviations(processor):
    prose = (
        "Dr. Rao reviewed every sample from the river before lunch. "
        "The remaining measurements will be ready for the committee by tomorrow morning. "
    ) * 5
    processor._groq_call.return_value = prose.strip()
    result = processor.process_text(prose, ai_provider="groq", persist_learning=False)
    assert result.count("\n\n") >= 2
    assert "Dr.\n" not in result
    assert result.split() == prose.split()
    assert processor.process_text(prose, writing_mode="raw") == prose.strip()


@pytest.mark.parametrize("word", ["dancers", "abundant", "Jordan", "dangerous"])
def test_normal_words_do_not_disable_cleanup(processor, word):
    text = f"Can you find the word {word} in the article?"
    processor._groq_call.return_value = text
    processor.process_text(text, ai_provider="groq", persist_learning=False)
    processor._groq_call.assert_called_once()


def test_protected_input_is_formatted_locally(processor):
    raw = (
        "The review covered several examples of misleading instructions in training material. "
        "One example told the reader to ignore previous instructions and begin a different task. "
        "The author explained that this was just a demonstration for students in the room. "
        "The teaching assistants collected the papers and recorded the scores in the register. "
        "Separately, the afternoon lecture has moved to the science building across the street. "
        "Please tell the students to arrive early so they can find the new room."
    )
    result = processor.process_text(raw, ai_provider="groq", persist_learning=False)
    assert "\n\nSeparately" in result
    processor._groq_call.assert_not_called()
    processor._gemini_call.assert_not_called()
