"""Native onboarding surfaces, shared with the Rota Hub design system."""

from __future__ import annotations

import sys

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QHBoxLayout,
    QKeySequenceEdit,
    QProgressBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.components.hub import button, label, section


def _step(number, title, description):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(16)
    layout.addWidget(label(f"SETUP {number} / 4", "SectionLabel"))
    layout.addWidget(label(title, "StepTitle"))
    layout.addWidget(label(description, "StepBody"))
    return widget, layout


def _hotkey_display_name(value):
    return QKeySequence(value or "F9").toString(QKeySequence.SequenceFormat.NativeText)


def build_step_welcome(dialog):
    widget, layout = _step(
        1,
        "Make room for your voice",
        "Choose a shortcut, check your microphone, then try a sentence here.",
    )
    frame, content = section()
    content.addWidget(label("Your dictation shortcut", "SectionTitle"))
    content.addWidget(
        label(
            "Click the field and press a key combination. Choose a shortcut that does not conflict with your other apps."
        )
    )
    current = dialog._config.get("hotkey", "f9") if dialog._config else "f9"
    current = current if isinstance(current, str) and current else "f9"
    dialog._hotkey_edit = QKeySequenceEdit(QKeySequence(current))
    dialog._hotkey_edit.setAccessibleName("Dictation shortcut")
    dialog._hotkey_edit.setMaximumSequenceLength(1)
    dialog._hotkey_edit.keySequenceChanged.connect(dialog._hotkey_changed)
    content.addWidget(dialog._hotkey_edit)
    dialog._hotkey_status = label(
        "Shortcut registration is checked when dictation starts.", "FieldHint"
    )
    content.addWidget(dialog._hotkey_status)
    layout.addWidget(frame)
    layout.addWidget(
        label(
            "Local transcription runs on your computer. If you configure cloud transcription or formatting, audio or text is sent to the selected provider. You can review providers in Settings.",
            "StepBody",
        )
    )
    layout.addStretch()
    return widget


def build_step_audio(dialog):
    widget, layout = _step(
        2,
        "Check your microphone",
        "Speak normally during a short input test. The test reads your selected microphone and does not save the audio.",
    )
    frame, content = section()
    dialog._audio_device_label = label(
        str(dialog._config.get("microphone_device", "") or "System default microphone")
        if dialog._config
        else "System default microphone",
        "SectionTitle",
    )
    content.addWidget(dialog._audio_device_label)
    dialog._audio_meter = QProgressBar()
    dialog._audio_meter.setRange(0, 100)
    dialog._audio_meter.setValue(0)
    dialog._audio_meter.setTextVisible(False)
    dialog._audio_meter.setAccessibleName("Microphone input level")
    content.addWidget(dialog._audio_meter)
    dialog._audio_status = label("Not checked. You can continue and test later.", "FieldHint")
    content.addWidget(dialog._audio_status)
    controls = QHBoxLayout()
    dialog._audio_test_btn = button("Test microphone", dialog._test_microphone)
    controls.addWidget(dialog._audio_test_btn)
    dialog._audio_stop_btn = button("Stop test", dialog._stop_audio_test)
    dialog._audio_stop_btn.setVisible(False)
    controls.addWidget(dialog._audio_stop_btn)
    controls.addStretch()
    content.addLayout(controls)
    layout.addWidget(frame)
    if sys.platform == "darwin":
        guidance = "In System Settings, open Privacy & Security. Allow Microphone access for Rota. Accessibility access is also needed to insert text into other apps. Return here to recheck access."
    elif sys.platform == "win32":
        guidance = "In Windows Settings, open Privacy & security → Microphone. Turn on microphone access and access for desktop apps. Return here and test again after making changes."
    else:
        guidance = "Check your system sound input and desktop permission prompts. Wayland may require a desktop portal or supported compositor for shortcuts and typing. A microphone test does not verify text insertion."
    layout.addWidget(label(guidance, "StepBody"))
    dialog._permission_status = label("Microphone permission has not been checked.", "FieldHint")
    layout.addWidget(dialog._permission_status)
    layout.addStretch()
    return widget


def build_step_practice(dialog):
    widget, layout = _step(
        3,
        "Try one sentence",
        "Keep this field focused and use your shortcut. For example: “I will send the notes after our meeting.”",
    )
    dialog._practice_input = QTextEdit()
    dialog._practice_input.setAccessibleName("Dictation practice text")
    dialog._practice_input.setPlaceholderText("Your real dictation result appears here.")
    dialog._practice_input.setMinimumHeight(150)
    layout.addWidget(dialog._practice_input, 1)
    dialog._practice_status = label(
        "Not tried. Typing in this field does not verify dictation.", "FieldHint"
    )
    layout.addWidget(dialog._practice_status)
    dialog._practice_btn = button("Start practice", dialog._start_practice, primary=True)
    layout.addWidget(dialog._practice_btn)
    layout.addWidget(
        label(
            "Practice uses your configured transcription and formatting providers. You can skip practice and return later.",
            "StepBody",
        )
    )
    return widget


def build_step_ready(dialog):
    widget, layout = _step(
        4,
        "Your setup, at a glance",
        "Checked items reflect tests you completed in this session. You can revisit setup from Settings.",
    )
    frame, content = section()
    dialog._ready_shortcut = label("Shortcut", "SectionTitle")
    dialog._ready_audio = label("Microphone: not checked")
    dialog._ready_practice = label("Dictation practice: not checked")
    content.addWidget(dialog._ready_shortcut)
    content.addWidget(dialog._ready_audio)
    content.addWidget(dialog._ready_practice)
    layout.addWidget(frame)
    dialog._ready_note = label(
        "Setup is not yet verified. Choose Set up later to open Rota without marking setup complete.",
        "StepBody",
    )
    layout.addWidget(dialog._ready_note)
    layout.addStretch()
    return widget
