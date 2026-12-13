"""Independent review regressions for accepted inference results."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services.inference_process import InferenceProcess


@pytest.mark.parametrize("failing_operation", ["learn", "save"])
def test_learning_failure_does_not_discard_accepted_rewrite(failing_operation):
    profile = Mock()
    profile.to_prompt_injection.return_value = "Current user style"
    dictionary = Mock()
    dictionary._terms = {"Rota": 3}
    if failing_operation == "learn":
        dictionary.learn_from_text.side_effect = OSError("disk unavailable")
    else:
        profile.save.side_effect = OSError("disk unavailable")
    ai = SimpleNamespace(
        writing_mode="clean",
        ai_provider="gemini",
        ollama_model="model",
        ollama_url="http://localhost:11434",
        _groq_api_key="",
        _gemini_api_key="",
        personal_dict=dictionary,
        _get_style_profile=lambda: profile,
    )
    process = InferenceProcess()
    process.call = Mock(return_value=("Accepted polished output", "Accepted polished output"))

    result = process.rewrite(ai, "Unpolished transcript", lambda: None)

    assert result == "Accepted polished output"
    dictionary.learn_from_text.assert_called_once_with("Accepted polished output")


def test_quit_subscribes_before_interruption_can_finish_worker():
    from app.rota_app import RotaApp

    callbacks = []
    worker = Mock()
    worker.isRunning.return_value = True
    worker.finished.connect.side_effect = lambda callback, *_: callbacks.append(callback)

    def finish_immediately():
        for callback in callbacks:
            callback()

    worker.requestInterruption.side_effect = finish_immediately
    owner = SimpleNamespace(
        _processor_thread=worker,
        _processing_session_id="active",
        _exit_pending=False,
        recorder=Mock(),
        show_toast=Mock(),
        exit_app=Mock(),
    )

    RotaApp.exit_app(owner)

    assert owner._processing_session_id is None
    owner.exit_app.assert_called_once_with()
    assert owner._exit_pending
