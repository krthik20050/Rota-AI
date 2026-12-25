"""Resumable, evidence-based native setup for Rota dictation."""

from __future__ import annotations

import sys
import threading
import time

from PySide6.QtCore import QEvent, Qt, Signal, Slot
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QScrollArea, QStackedWidget, QVBoxLayout

from ui.components.hub import button, label
from ui.pages._onboarding_steps import (
    build_step_audio,
    build_step_practice,
    build_step_ready,
    build_step_welcome,
)
from ui.styles.onboarding_qss import ONBOARDING_QSS


class OnboardingDialog(QDialog):
    """Four steps. Only actual input and pipeline results verify setup."""

    finished_signal = Signal()
    practice_ready = Signal()
    practice_requested = Signal()
    practice_cancelled = Signal()
    _audio_result = Signal(object)
    _audio_level = Signal(object)
    _WELCOME, _AUDIO, _PRACTICE, _READY = range(4)
    _TOTAL_STEPS = 4

    def __init__(self, config=None, parent=None):
        super().__init__(parent)
        self._config = config
        self._previously_complete = (
            bool(config.get("onboarding_complete", False)) if config else False
        )
        self._step = 0
        self._closing = False
        self._audio_verified = False
        self._practice_verified = False
        self._practice_active = False
        self._audio_generation = 0
        self._audio_cancel = None
        self._audio_result.connect(self._receive_audio_result)
        self._audio_level.connect(self._receive_audio_level)
        self.setWindowTitle("Set up Rota")
        self.setMinimumSize(620, 600)
        self.resize(660, 680)
        self.setStyleSheet(ONBOARDING_QSS)
        self._build_ui()
        saved = config.get("onboarding_step", 0) if config else 0
        self._show_step(saved if isinstance(saved, int) and 0 <= saved < 4 else 0)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 28, 36, 28)
        root.setSpacing(24)
        self._container = QFrame()
        self._container.setObjectName("OBContainer")
        layout = QVBoxLayout(self._container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        progress = QHBoxLayout()
        progress.addWidget(label("Rota.ai", "Brand"))
        progress.addStretch()
        self._dots = []
        for _ in range(4):
            dot = QFrame()
            dot.setFixedSize(34, 6)
            self._dots.append(dot)
            progress.addWidget(dot)
        layout.addLayout(progress)
        self._stack = QStackedWidget()
        for builder in (
            build_step_welcome,
            build_step_audio,
            build_step_practice,
            build_step_ready,
        ):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            body = builder(self)
            body.setObjectName("PageContent")
            scroll.setWidget(body)
            self._stack.addWidget(scroll)
        layout.addWidget(self._stack, 1)
        self._save_status = label("", "FieldHint")
        self._save_status.setVisible(False)
        layout.addWidget(self._save_status)
        footer = QHBoxLayout()
        self._skip_btn = button("Set up later", self._skip)
        footer.addWidget(self._skip_btn)
        footer.addStretch()
        self._back_btn = button("Back", self._prev)
        footer.addWidget(self._back_btn)
        self._next_btn = button("Continue", self._next, primary=True)
        self._next_btn.setAutoDefault(False)
        footer.addWidget(self._next_btn)
        layout.addLayout(footer)
        root.addWidget(self._container)

    def _persist(self, values):
        if not self._config:
            return True
        try:
            for key, value in values.items():
                self._config.set(key, value)
            self._config.save()
            self._save_status.hide()
            self._save_status.setText("")
            return True
        except Exception:
            self._save_status.show()
            self._save_status.setText(
                "Could not save setup progress. Check that Rota can write its configuration."
            )
            return False

    def _hotkey_changed(self, sequence):
        self._hotkey_status.setText(
            "Shortcut selected. Continue to save it; registration is checked when dictation starts."
        )

    def _collect_step_data(self, step):
        if step != self._WELCOME:
            return True
        sequence = self._hotkey_edit.keySequence()
        if sequence.isEmpty():
            self._hotkey_status.setText("Choose one shortcut before continuing.")
            return False
        value = sequence.toString(QKeySequence.SequenceFormat.PortableText).lower()
        value = value.replace("cmd", "meta")
        if "," in value or value in {"esc", "escape", "enter", "return", "space"}:
            self._hotkey_status.setText(
                "Use a function key or a combination with Ctrl, Alt, or Shift."
            )
            return False
        return self._persist(
            {"hotkey": value, "speech_language": self.language_combo.currentData()}
        )

    def _show_step(self, idx):
        idx = max(0, min(3, int(idx)))
        if self._step == self._AUDIO and idx != self._AUDIO:
            self._stop_audio_test()
        if self._step == self._PRACTICE and idx != self._PRACTICE:
            self._cancel_practice()
        self._step = idx
        self._stack.setCurrentIndex(idx)
        self._back_btn.setVisible(idx > 0)
        self._skip_btn.setVisible(True)
        self._next_btn.setText("Finish setup" if idx == self._READY else "Continue")
        for i, dot in enumerate(self._dots):
            dot.setObjectName("DotActive" if i <= idx else "DotInactive")
            dot.style().unpolish(dot)
            dot.style().polish(dot)
        self._persist({"onboarding_step": idx})
        if idx == self._READY:
            self._update_ready()
        elif idx == self._AUDIO:
            self._check_platform_permissions()
        elif idx == self._PRACTICE:
            self._practice_input.setFocus()
            self.practice_ready.emit()

    def _next(self):
        if not self._collect_step_data(self._step):
            return
        if self._step < self._READY:
            self._show_step(self._step + 1)
        elif self._audio_verified and self._practice_verified:
            self._finish()
        else:
            self._skip()

    def _prev(self):
        if self._step > 0:
            self._show_step(self._step - 1)

    def _update_ready(self):
        shortcut = self._hotkey_edit.keySequence().toString(QKeySequence.SequenceFormat.NativeText)
        self._ready_language.setText(f"Spoken language: {self.language_combo.currentText()}")
        self._ready_shortcut.setText(f"Shortcut: {shortcut}")
        self._ready_audio.setText(
            "Microphone: input detected in test"
            if self._audio_verified
            else "Microphone: not verified"
        )
        self._ready_practice.setText(
            "Practice: real dictation result received"
            if self._practice_verified
            else "Practice: not verified"
        )
        verified = self._audio_verified and self._practice_verified
        self._next_btn.setText("Finish setup" if verified else "Set up later")
        self._skip_btn.setVisible(verified)
        self._ready_note.setText(
            "Your microphone and in-app dictation were tested. Text insertion into other apps may still need system permission."
            if verified
            else "Setup is not yet verified. Set up later opens Rota without marking setup complete."
        )

    def _close_setup(self, complete, skipped):
        if self._closing:
            return
        if not self._collect_step_data(self._WELCOME):
            return
        if not self._persist(
            {
                "onboarding_complete": complete or self._previously_complete,
                "onboarding_skipped": skipped,
                "onboarding_step": self._step,
            }
        ):
            return
        self._closing = True
        self._stop_audio_test()
        self._cancel_practice()
        self.accept()
        self.finished_signal.emit()

    def _finish(self):
        self._close_setup(
            self._step == self._READY and self._audio_verified and self._practice_verified, False
        )

    def _skip(self):
        self._close_setup(False, True)

    def reject(self):
        self._stop_audio_test()
        self._cancel_practice()
        self._persist(
            {"onboarding_step": self._step, "onboarding_complete": self._previously_complete}
        )
        self._closing = True
        super().reject()

    def closeEvent(self, event):
        self._stop_audio_test()
        self._cancel_practice()
        self._persist(
            {"onboarding_step": self._step, "onboarding_complete": self._previously_complete}
        )
        self._closing = True
        super().closeEvent(event)

    def _check_platform_permissions(self):
        if sys.platform == "darwin":
            try:
                from plat.macos_setup import check_accessibility

                result = check_accessibility()
                self._permission_status.setText(
                    "Accessibility access allowed. Microphone access needs an input test."
                    if result.ok
                    else "Accessibility access is needed to insert text into other apps. Microphone access needs an input test."
                )
            except Exception:
                self._permission_status.setText(
                    "Could not check Accessibility access. Check System Settings; microphone access needs an input test."
                )
        elif not self._audio_verified:
            self._permission_status.setText(
                "Microphone permission is unchecked until an input test succeeds."
            )

    def changeEvent(self, event):
        super().changeEvent(event)
        if (
            event.type() == QEvent.Type.ActivationChange
            and self.isActiveWindow()
            and hasattr(self, "_permission_status")
        ):
            self._check_platform_permissions()

    def _test_microphone(self):
        self._stop_audio_test()
        self._audio_verified = False
        self._audio_generation += 1
        generation = self._audio_generation
        stop = threading.Event()
        self._audio_cancel = stop
        self._audio_test_btn.setEnabled(False)
        self._audio_stop_btn.setVisible(True)
        self._audio_status.setText("Opening your default microphone. Speak for four seconds.")
        self._audio_meter.setValue(0)

        def send(signal, payload):
            if stop.is_set():
                return
            try:
                signal.emit(payload)
            except RuntimeError:
                stop.set()

        def run():
            # Device discovery and stream opening never block the GUI thread.
            try:
                import numpy as np
                import sounddevice as sd

                selected_device = self._config.get("microphone_device", "") if self._config else ""
                device = sd.query_devices(selected_device or None, kind="input")
                peak, samples = 0.0, 0
                lock = threading.Lock()

                def callback(data, frames, timing, status):
                    nonlocal peak, samples
                    level = float(np.sqrt(np.mean(np.square(data))))
                    with lock:
                        peak = max(peak, level)
                        samples += frames
                    send(self._audio_level, (generation, min(100, int(level * 500))))

                # Match the recorder's 16 kHz mono default-device input.
                with sd.InputStream(
                    device=selected_device or None,
                    samplerate=16000,
                    channels=1,
                    dtype="float32",
                    callback=callback,
                ):
                    end = time.monotonic() + 4.0
                    while time.monotonic() < end and not stop.wait(0.05):
                        pass
                with lock:
                    heard = samples > 0 and peak >= 0.002
                message = (
                    "Input detected. Microphone access worked for this test."
                    if heard
                    else "Input opened, but no clear signal was detected. Check your input device and speak closer, then test again."
                )
                send(
                    self._audio_result,
                    (generation, heard, str(device.get("name", "Default microphone")), message),
                )
            except Exception:
                send(
                    self._audio_result,
                    (
                        generation,
                        False,
                        "System default microphone",
                        "Could not open microphone input. Check microphone permissions, select a working default input in system settings, then test again.",
                    ),
                )

        threading.Thread(target=run, daemon=True, name="rota-setup-audio").start()

    @Slot(object)
    def _receive_audio_level(self, result):
        generation, value = result
        if generation == self._audio_generation and not self._closing:
            self._audio_meter.setValue(value)

    @Slot(object)
    def _receive_audio_result(self, result):
        generation, verified, device, message = result
        if generation != self._audio_generation or self._closing:
            return
        self._audio_verified = verified
        self._audio_device_label.setText(device)
        self._audio_status.setText(message)
        self._permission_status.setText(
            "Microphone access worked in this test. Other-app insertion is checked separately."
            if verified
            else "Microphone input is not verified."
        )
        self._audio_test_btn.setEnabled(True)
        self._audio_stop_btn.setVisible(False)
        self._audio_cancel = None

    def _stop_audio_test(self):
        if self._audio_cancel is not None:
            self._audio_cancel.set()
            self._audio_cancel = None
            self._audio_generation += 1
            if hasattr(self, "_audio_status"):
                self._audio_status.setText("Test stopped. Microphone input is not verified.")
                self._audio_test_btn.setEnabled(True)
                self._audio_stop_btn.setVisible(False)

    def _start_practice(self):
        self._practice_active = True
        self._practice_input.setFocus()
        self._practice_status.setText(
            "Use your shortcut to dictate into this field. Waiting for a real result."
        )
        self.practice_requested.emit()

    def _cancel_practice(self):
        if self._practice_active:
            self._practice_active = False
            self.practice_cancelled.emit()

    def set_practice_status(self, message):
        if not self._closing:
            self._practice_status.setText(str(message))
            self._practice_btn.setText(
                "Finish dictation" if "Listening" in str(message) else "Try dictation"
            )

    def receive_practice_error(self, message):
        if not self._closing:
            self._practice_status.setText(str(message))
            self._practice_verified = False

    def receive_practice_result(self, text):
        """Parent calls this only with the real configured pipeline's output."""
        if self._closing or not self._practice_active or self._step != self._PRACTICE:
            return
        if not isinstance(text, str) or not text.strip():
            self.receive_practice_error("No text was returned. Try a longer sentence.")
            return
        self._practice_input.setPlainText(text)
        self._practice_verified = True
        self._practice_status.setText("Dictation received. Review the text before continuing.")
        self._practice_btn.setText("Try again")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and hasattr(self, "_drag_pos"):
            delta = event.globalPosition().toPoint() - self._drag_pos
            self.move(self.x() + delta.x(), self.y() + delta.y())
            self._drag_pos = event.globalPosition().toPoint()
