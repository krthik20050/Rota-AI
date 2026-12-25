from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest


@pytest.mark.parametrize(
    "language,expected",
    [("en-IN", "en"), ("auto", None), ("hi", "hi"), ("ml", "ml"), ("ta", "ta"), ("en", "en")],
)
def test_recognition_language_reaches_both_backends(language, expected):
    from audio.transcriber import AudioTranscriber
    from services.inference_process import InferenceProcess

    t = AudioTranscriber(speech_language=language)
    assert t._model_size == ("base.en" if language == "en" else "base")
    t._ensure_model = Mock()
    t.model = Mock()
    t.model.transcribe.return_value = ([], None)
    t._get_groq_client = Mock()
    create = t._get_groq_client().audio.transcriptions.create
    create.return_value = "Where is the parcel?"
    samples = np.ones(16000, dtype="float32")
    t._transcribe_local(samples)
    t._transcribe_groq(samples)
    assert t.model.transcribe.call_args.kwargs["language"] == expected
    assert create.call_args.kwargs.get("language") == expected
    assert InferenceProcess._speech_settings(t)["constructor"]["speech_language"] == language


def test_contextual_formatting_preserves_followups():
    from ai.text_utils import format_dictation

    source = "Hi Asha, the studio is available tomorrow. Please bring a tripod, a lens, and spare batteries. Can you meet me at 10:30? Thanks, Ravi"
    result = format_dictation(source, "email")
    assert result.startswith("Hi Asha,\n\nThe studio")
    assert "• a tripod\n• a lens\n• spare batteries\n\nCan you meet me at 10:30?" in result
    assert result.endswith("\n\nThanks,\nRavi")
    assert format_dictation(result, "email") == result
    assert format_dictation(source, "terminal") == source
    assert format_dictation("We should go now.", "chat") == "We should go now."
    assert format_dictation("Please bring one item.", "document") == "Please bring one item."


def test_language_and_long_text_guards():
    from ai.text_utils import _build_dynamic_prompt, _is_too_different, _paragraphs

    text = "कल हम कोच्चि से सुबह आठ बजे ट्रेन पकड़ेंगे। रास्ते में चाय के लिए रुकना है।"
    assert _is_too_different("Tomorrow we catch the train.", text)
    assert not _is_too_different(text, text)
    assert _is_too_different(
        "The project is ready for launch.", " ".join(str(i) for i in range(95))
    )
    assert "script" in _build_dynamic_prompt(
        "clean", SimpleNamespace(category="chat"), compact=True
    )
    long = " ".join(f"अगले सप्ताह हम शहर में एक नई दुकान खोलने जा रहे हैं {i}।" for i in range(9))
    assert "\n\n" in _paragraphs(long)
    assert _paragraphs(long).split() == long.split()


def test_motion_stops_and_discards_previous_audio():
    from PySide6.QtWidgets import QApplication

    from ui.overlay.waveform_widget import WaveformWidget

    app = QApplication.instance() or QApplication([])
    wave = WaveformWidget()
    wave.set_active(True)
    wave.start()
    wave.set_audio_level(1)
    wave.stop()
    assert max(wave._targets) == wave.MIN_H
    assert not wave._timer.isActive()
    assert app


def test_script_guard_keeps_code_switching_and_rejects_decoder_loops():
    from audio.languages import valid_script
    from audio.transcriber import _strip_hallucinations

    assert valid_script("कल project meeting है।", "hi")
    assert valid_script("Send the PDF file.", "ml")
    assert not valid_script("நான் இன்று வீட்டில்", "ml")
    assert not valid_script("ہم کل دہلی سے چلیں گے", "hi")
    assert not _strip_hallucinations("കാ" * 35)


def test_language_setup_and_tab_persist(tmp_path):
    from PySide6.QtWidgets import QApplication, QPushButton

    from data.config import ConfigManager
    from ui.onboarding import OnboardingDialog
    from ui.pages.settings_page import SettingsPage

    app = QApplication.instance() or QApplication([])
    config = ConfigManager(str(tmp_path / "config.json"))
    dialog = OnboardingDialog(config)
    dialog.language_combo.setCurrentIndex(dialog.language_combo.findData("ml"))
    next(b for b in dialog.findChildren(QPushButton) if b.text() == "Use Tab").click()
    assert dialog._collect_step_data(0)
    assert config.get("hotkey") == "tab"
    assert config.get("speech_language") == "ml"
    page = SettingsPage(config)
    page._load_config()
    assert page.speech_language_combo.currentData() == "ml"
    assert not page.live_feedback_check.isHidden()
    page.deleteLater()
    dialog.deleteLater()
    assert app


def test_list_leading_request_keeps_schedule_and_question():
    from ai.text_utils import format_dictation

    result = format_dictation(
        "Please bring a receipt, a notebook, and a pen to the meeting tomorrow. Can you arrive early?",
        "email",
    )
    assert (
        result
        == "Please bring the following to the meeting tomorrow:\n• a receipt\n• a notebook\n• a pen\n\nCan you arrive early?"
    )
