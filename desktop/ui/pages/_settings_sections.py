"""
Section-building helpers for SettingsWindow._init_ui.
Each function receives the dialog instance as `dlg` and a parent layout,
builds the widgets, attaches them to `dlg`, and adds them to `parent`.
"""

import threading

from PySide6.QtCore import QObject, Qt, Signal, Slot
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ui.styles.tokens import COLORS
from ui.widgets.combo_boxes import NonScrollComboBox, SmartComboBox


class _SettingsCompletion(QObject):
    """Deliver worker results to the widget's GUI thread."""

    completed = Signal(object)

    def __init__(self, parent, callback):
        super().__init__(parent)
        self._callback = callback
        self.completed.connect(self._deliver)

    @Slot(object)
    def _deliver(self, result):
        self._callback(result)
        self.deleteLater()


def build_recording_section(dlg, parent):
    """Recording section: hotkey, mode, model, quality, threads, live feedback."""

    form = QFormLayout()
    form.setSpacing(8)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    form.setFormAlignment(Qt.AlignmentFlag.AlignTop)

    # Hotkey display + record button
    hk_row_w = QWidget()
    hk_row = QHBoxLayout(hk_row_w)
    hk_row.setContentsMargins(0, 0, 0, 0)
    hk_row.setSpacing(8)

    current_hk = dlg.config.get("hotkey", "tab") if hasattr(dlg, "config") else "tab"
    from ui.pages._settings_sections import _hotkey_display_name

    dlg.hotkey_display = QLabel(_hotkey_display_name(current_hk))
    dlg.hotkey_display.setObjectName("HotkeyPill")
    dlg.hotkey_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
    dlg.hotkey_display.setMinimumHeight(36)
    dlg.hotkey_display.setMinimumWidth(96)
    hk_row.addWidget(dlg.hotkey_display)

    import sys

    if sys.platform == "win32":

        def use_left_alt():
            dlg.pending_hotkey = "alt_l"
            dlg.hotkey_display.setText("Left Alt")
            dlg.hotkey_mode_combo.setCurrentIndex(dlg.hotkey_mode_combo.findData("toggle"))
            dlg.activation_shortcut_label.setText("Left Alt")
            dlg.hotkey_status.setText(
                "Save to apply. Tap Left Alt to start or stop. Alt+Tab stays available."
            )
            dlg.hotkey_status.show()

        preset = QPushButton("Use Left Alt")
        preset.setMinimumHeight(36)
        preset.clicked.connect(use_left_alt)
        hk_row.addWidget(preset)

        def use_middle_click():
            dlg.pending_hotkey = "mouse_middle"
            dlg.hotkey_display.setText("Middle click")
            dlg.activation_shortcut_label.setText("Middle click")
            dlg.hotkey_mode_combo.setCurrentIndex(dlg.hotkey_mode_combo.findData("toggle"))
            dlg.hotkey_status.setText(
                "Replaces normal middle-click actions while Rota is running. Scrolling still works."
            )
            dlg.hotkey_status.setWordWrap(True)
            dlg.hotkey_status.show()

        middle = QPushButton("Use middle click")
        middle.setMinimumHeight(36)
        middle.clicked.connect(use_middle_click)
        hk_row.addWidget(middle)

    dlg.hotkey_record_btn = QPushButton("Record shortcut")
    dlg.hotkey_record_btn.setObjectName("RecordHotkeyBtn")
    dlg.hotkey_record_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    dlg.hotkey_record_btn.setMinimumHeight(36)
    dlg.hotkey_record_btn.clicked.connect(lambda: _start_settings_hotkey_capture(dlg))
    hk_row.addWidget(dlg.hotkey_record_btn)
    if sys.platform == "win32":
        change = QPushButton("Change")
        change.setObjectName("Plain")
        change.setCheckable(True)
        for control in (preset, middle, dlg.hotkey_record_btn):
            control.hide()
            change.toggled.connect(control.setVisible)
        hk_row.insertWidget(1, change)
    hk_row.addStretch()

    form.addRow(
        dlg._field_label("Dictation shortcut"),
        hk_row_w,
    )

    dlg.hotkey_status = QLabel("")
    dlg.hotkey_status.setObjectName("FieldHint")
    dlg.hotkey_status.setVisible(False)
    form.addRow(dlg.hotkey_status)

    dlg.hotkey_mode_combo = NonScrollComboBox()
    dlg.hotkey_mode_combo.add_option("Hold to record", "hold")
    dlg.hotkey_mode_combo.add_option("Tap to start and stop", "toggle", recommended=True)
    modes = QWidget()
    mode_row = QHBoxLayout(modes)
    mode_row.setContentsMargins(0, 0, 0, 0)
    mode_row.setSpacing(0)
    dlg.hotkey_mode_combo.setParent(modes)
    dlg.hotkey_mode_combo.hide()
    for text, value in [("Tap to toggle", "toggle"), ("Hold to talk", "hold")]:
        option = QPushButton(text)
        option.setObjectName("Mode")
        option.setCheckable(True)
        option.setAutoExclusive(True)
        option.setChecked(value == dlg.hotkey_mode_combo.currentData())
        option.clicked.connect(
            lambda _, v=value: dlg.hotkey_mode_combo.setCurrentIndex(
                dlg.hotkey_mode_combo.findData(v)
            )
        )
        dlg.hotkey_mode_combo.currentIndexChanged.connect(
            lambda _, b=option, v=value: b.setChecked(v == dlg.hotkey_mode_combo.currentData())
        )
        mode_row.addWidget(option)
    mode_row.addStretch()
    form.addRow(dlg._field_label("Recording mode"), modes)

    from audio.languages import LANGUAGES

    dlg.speech_language_combo = NonScrollComboBox()
    dlg.speech_language_combo.setAccessibleName("Spoken language")
    for code, name in LANGUAGES.items():
        dlg.speech_language_combo.add_option(name, code)
    dlg.speech_language_combo.setMaximumWidth(300)
    form.addRow(dlg._field_label("Spoken language"), dlg.speech_language_combo)
    dlg.live_feedback_check = QCheckBox("Transcribe during pauses")
    dlg.live_feedback_check.setObjectName("PauseSwitch")
    dlg.language_hint = QLabel()
    dlg.language_hint.setObjectName("FieldHint")
    dlg.language_hint.setWordWrap(True)

    form.addRow(dlg.live_feedback_check)

    dlg._add_form_section(parent, form)

    dlg.advanced_recording_button = QPushButton("Advanced transcription settings")
    dlg.advanced_recording_button.setCheckable(True)
    dlg.advanced_recording_button.setAccessibleName("Advanced transcription settings")
    parent.addWidget(dlg.advanced_recording_button)
    dlg.advanced_recording_panel = QWidget()
    form = QFormLayout(dlg.advanced_recording_panel)
    form.addRow(dlg.language_hint)
    form.setSpacing(8)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
    note = QLabel(
        "These controls tune local transcription. Cloud transcription uses its provider's model."
    )
    note.setWordWrap(True)
    form.addRow(note)
    parent.addWidget(dlg.advanced_recording_panel)
    dlg.advanced_recording_panel.hide()
    dlg.advanced_recording_button.toggled.connect(dlg.advanced_recording_panel.setVisible)

    dlg.model_size_combo = NonScrollComboBox()
    dlg.model_size_combo.add_option("tiny (fastest, least accurate)", "tiny")
    dlg.model_size_combo.add_option("base (fast, decent accuracy)", "base")
    dlg.model_size_combo.add_option("base.en (English only, faster)", "base.en", recommended=True)
    dlg.model_size_combo.add_option("small (better accuracy, slower)", "small")
    dlg.model_size_combo.add_option("small.en (English, balanced)", "small.en")
    dlg.model_size_combo.add_option("medium (high accuracy, slow)", "medium")
    dlg.model_size_combo.add_option("large-v3 (best accuracy, very slow)", "large-v3")
    form.addRow(
        dlg._field_label(
            "Whisper Model", "Larger models are more accurate but use more CPU and RAM."
        ),
        dlg.model_size_combo,
    )

    def update_language_hint():
        from audio.languages import compatible_model

        lang = dlg.speech_language_combo.currentData()
        model = compatible_model(dlg.model_size_combo.currentData(), lang)
        note = f"Local model: {model}."
        if lang in {"ml", "ta"}:
            note += " Experimental. Cloud transcription uses Whisper Large V3. Check spellings before sending."
        elif lang == "en-IN":
            note += " Indian English spelling and local names. Check unfamiliar names."
        dlg.language_hint.setText(note)

    dlg.model_size_combo.currentIndexChanged.connect(update_language_hint)
    dlg.speech_language_combo.currentIndexChanged.connect(update_language_hint)
    update_language_hint()
    dlg.quality_combo = NonScrollComboBox()
    dlg.quality_combo.add_option("High Accuracy (uses beam search)", "high")
    dlg.quality_combo.add_option("Balanced", "balanced", recommended=True)
    dlg.quality_combo.add_option("Fast (Greedy) (quickest, least precise)", "fast")
    form.addRow(
        dlg._field_label(
            "Transcription Quality",
            "Controls the decoding strategy. Balanced is best for most use cases.",
        ),
        dlg.quality_combo,
    )

    dlg.cpu_threads_combo = NonScrollComboBox()
    dlg.cpu_threads_combo.add_option("Auto-detect", 0, recommended=True)
    dlg.cpu_threads_combo.add_option("1 Thread", 1)
    dlg.cpu_threads_combo.add_option("2 Threads", 2)
    dlg.cpu_threads_combo.add_option("4 Threads", 4)
    dlg.cpu_threads_combo.add_option("8 Threads", 8)
    form.addRow(
        dlg._field_label(
            "CPU Threads",
            "Number of CPU threads for transcription. Auto-detect is best unless you want to limit CPU usage.",
        ),
        dlg.cpu_threads_combo,
    )


def _test_groq_key(key: str) -> tuple[bool, str]:
    """Test a Groq API key by listing models. Returns (ok, message)."""
    try:
        from groq import Groq

        client = Groq(api_key=key)
        client.models.list()
        return True, "Groq API key is valid ✓"
    except Exception as e:
        return False, f"Groq test failed: {str(e)[:80]}"


def _test_gemini_key(key: str) -> tuple[bool, str]:
    """Test a Gemini API key by listing models. Returns (ok, message)."""
    try:
        import json
        import urllib.error
        import urllib.request

        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={key}"
        with urllib.request.urlopen(url, timeout=10) as resp:  # nosec B310: URL is hardcoded to generativelanguage.googleapis.com
            data = json.loads(resp.read())
            if "models" in data:
                return True, "Gemini API key is valid ✓"
            return False, "Unexpected response from Gemini API"
    except urllib.error.HTTPError as e:
        return False, f"Gemini test failed (HTTP {e.code})"
    except Exception as e:
        return False, f"Gemini test failed: {str(e)[:80]}"


def build_api_keys_section(dlg, parent):
    """API Keys section: Gemini + Groq + Test buttons."""
    dlg._add_section(
        parent, "API Keys", "Keys are stored locally and sent to the selected provider when used."
    )

    key_form = QFormLayout()
    key_form.setSpacing(8)
    key_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    key_form.setFormAlignment(Qt.AlignmentFlag.AlignTop)

    # --- Gemini row: input + Test button ---
    gem_row = QWidget()
    gem_lay = QHBoxLayout(gem_row)
    gem_lay.setContentsMargins(0, 0, 0, 0)
    gem_lay.setSpacing(6)

    dlg.gemini_key_input = QLineEdit()
    dlg.gemini_key_input.setPlaceholderText("AIzaSy… (from aistudio.google.com)")
    dlg.gemini_key_input.setEchoMode(QLineEdit.EchoMode.Password)
    gem_lay.addWidget(dlg.gemini_key_input, 1)

    dlg.gemini_test_btn = QPushButton("Test")
    dlg.gemini_test_btn.setObjectName("TestKeyBtn")
    dlg.gemini_test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    dlg.gemini_test_btn.setMinimumWidth(76)
    dlg.gemini_test_btn.clicked.connect(lambda: _test_api_key_thread(dlg, "gemini"))
    gem_lay.addWidget(dlg.gemini_test_btn)

    key_form.addRow(
        dlg._field_label(
            "Gemini API Key",
            "Used for Smart Formatting. Get a free key at aistudio.google.com/app/apikey",
        ),
        gem_row,
    )

    dlg.gemini_key_status = QLabel("")
    dlg.gemini_key_status.setObjectName("FieldHint")
    dlg.gemini_key_status.setVisible(False)
    key_form.addRow(dlg.gemini_key_status)

    # --- Groq row: input + Test button ---
    groq_row = QWidget()
    groq_lay = QHBoxLayout(groq_row)
    groq_lay.setContentsMargins(0, 0, 0, 0)
    groq_lay.setSpacing(6)

    dlg.groq_key_input = QLineEdit()
    dlg.groq_key_input.setPlaceholderText("gsk_… (from console.groq.com/keys)")
    dlg.groq_key_input.setEchoMode(QLineEdit.EchoMode.Password)
    groq_lay.addWidget(dlg.groq_key_input, 1)

    dlg.groq_test_btn = QPushButton("Test")
    dlg.groq_test_btn.setObjectName("TestKeyBtn")
    dlg.groq_test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    dlg.groq_test_btn.setMinimumWidth(76)
    dlg.groq_test_btn.clicked.connect(lambda: _test_api_key_thread(dlg, "groq"))
    groq_lay.addWidget(dlg.groq_test_btn)

    key_form.addRow(
        dlg._field_label(
            "Groq API Key",
            "Used for cloud transcription (optional). Get a free key at console.groq.com",
        ),
        groq_row,
    )

    dlg.groq_key_status = QLabel("")
    dlg.groq_key_status.setObjectName("FieldHint")
    dlg.groq_key_status.setVisible(False)
    key_form.addRow(dlg.groq_key_status)

    dlg._add_form_section(parent, key_form)


def _test_api_key_thread(dlg, provider: str):
    """Test an API key in a background thread, updating the status label on completion."""
    if provider == "gemini":
        key = dlg.gemini_key_input.text().strip()
        btn = dlg.gemini_test_btn
        status_lbl = dlg.gemini_key_status
    else:
        key = dlg.groq_key_input.text().strip()
        btn = dlg.groq_test_btn
        status_lbl = dlg.groq_key_status

    if not key:
        status_lbl.setText("No API key entered")
        status_lbl.setObjectName("FieldHint")
        status_lbl.setVisible(True)
        return

    btn.setEnabled(False)
    btn.setText("Testing…")
    status_lbl.setText("Testing…")
    status_lbl.setObjectName("FieldHint")
    status_lbl.setVisible(True)

    def _done(result):
        ok, msg = result
        btn.setEnabled(True)
        btn.setText("Test")
        status_lbl.setText(msg)
        status_lbl.setStyleSheet(f"color: {COLORS['success'] if ok else COLORS['error']};")
        status_lbl.setVisible(True)

    completion = _SettingsCompletion(dlg, _done)

    def _run():
        result = _test_gemini_key(key) if provider == "gemini" else _test_groq_key(key)
        try:
            completion.completed.emit(result)
        except RuntimeError:
            pass  # Settings closed while the request was in flight.

    threading.Thread(target=_run, daemon=True).start()


def build_formatting_section(dlg, parent):
    """Formatting Settings section: smart formatting, provider, bg audio, startup."""
    dlg._add_section(
        parent, "Formatting Settings", "Configure smart text formatting and background audio"
    )

    ai_form = QFormLayout()
    ai_form.setSpacing(8)
    ai_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    ai_form.setFormAlignment(Qt.AlignmentFlag.AlignTop)

    dlg.ai_enabled_check = QCheckBox("Enable Smart Formatting")
    ai_form.addRow(
        dlg._field_label(
            "Smart Formatting",
            "Runs a language model to remove fillers, fix grammar, and polish your dictation.",
        ),
        dlg.ai_enabled_check,
    )

    dlg.spelling_check = QCheckBox("Use cloud spelling hints")
    ai_form.addRow(
        dlg._field_label(
            "English spelling",
            "Include up to eight dictionary terms, possibly names, with English audio sent to Groq. Local English recognition uses hints automatically with AI enabled.",
        ),
        dlg.spelling_check,
    )
    dlg.live_cleanup_check = QCheckBox("Start cleanup while speaking")
    ai_form.addRow(
        dlg._field_label(
            "Early cleanup (beta)",
            "In Clean mode with live transcription, send one completed phrase to your cloud provider before release. May use an extra request, even if cancelled.",
        ),
        dlg.live_cleanup_check,
    )
    dlg.ai_provider_combo = NonScrollComboBox()
    dlg.ai_provider_combo.add_option("Auto (Groq → Gemini fallback)", "auto", recommended=True)
    dlg.ai_provider_combo.add_option("Gemini Cloud LLM (best quality)", "gemini")
    dlg.ai_provider_combo.add_option("Groq Cloud LLM (ultra-fast)", "groq")
    dlg.ai_provider_combo.add_option("Ollama (local, offline)", "ollama")
    dlg.ai_provider_combo.add_option("None (regex only)", "none")
    ai_form.addRow(
        dlg._field_label(
            "Formatting Engine",
            "Auto tries Groq first, then Gemini Flash Lite. Use Ollama for fully offline processing.",
        ),
        dlg.ai_provider_combo,
    )

    dlg.bg_audio_combo = NonScrollComboBox()
    dlg.bg_audio_combo.add_option("Ignore (do nothing)", "none")
    dlg.bg_audio_combo.add_option("Mute System Volume", "mute")
    dlg.bg_audio_combo.add_option("Pause Media", "pause", recommended=True)
    ai_form.addRow(
        dlg._field_label(
            "Background Audio", "Controls what happens to media playback when you start recording."
        ),
        dlg.bg_audio_combo,
    )

    dlg.startup_check = QCheckBox("Launch Rota when you sign in")
    ai_form.addRow(
        dlg._field_label(
            "Startup",
            "Adds Rota to your OS login items so it launches automatically on sign-in.",
        ),
        dlg.startup_check,
    )

    dlg._add_form_section(parent, ai_form)


def build_shortcuts_section(dlg, parent):
    """Keyboard Shortcuts section: static reference table."""
    dlg._add_section(parent, "Keyboard Shortcuts", "Quick reference for keyboard commands")

    shortcuts_form = QFormLayout()
    shortcuts_form.setSpacing(12)

    dlg.activation_shortcut_label = QLabel(_hotkey_display_name(dlg.config.get("hotkey", "f9")))
    shortcuts_form.addRow(dlg.activation_shortcut_label, QLabel("Configured dictation shortcut"))
    shortcuts_form.addRow(QLabel("Escape"), QLabel("Cancel the current recording"))
    shortcuts_form.addRow(QLabel("Ctrl+C"), QLabel("Copy selected text in a text field"))

    dlg._add_form_section(parent, shortcuts_form)


def build_system_section(dlg, parent):
    """Actionable diagnostics without claiming permission or device readiness."""
    dlg._add_section(
        parent,
        "Input & permissions",
        "Check your microphone and practice dictation using the setup assistant.",
    )
    form = QFormLayout()
    form.setSpacing(8)
    import sys

    platform_hint = (
        "macOS requires Microphone permission for input and Accessibility permission for other-app insertion."
        if sys.platform == "darwin"
        else "Microphone access is checked by a real input test. Text insertion is checked separately in the target app."
    )
    status = QLabel(platform_hint)
    status.setWordWrap(True)
    status.setObjectName("FieldDesc")
    form.addRow(status)
    test = QPushButton("Check microphone & permissions")
    test.setAccessibleName("Open microphone and permission setup")
    test.setToolTip("Save the selected microphone and open its input test")
    test.clicked.connect(dlg._request_setup)
    form.addRow(test)
    dlg._add_form_section(parent, form)


def build_text_formatting_section(dlg, parent):
    """Text & Formatting section: writing mode, ollama settings, auto-stop."""
    dlg._add_section(
        parent, "Text & Formatting", "Configure text formatting modes and auto-stop behaviour"
    )

    ai_writing_form = QFormLayout()
    ai_writing_form.setSpacing(8)
    ai_writing_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    ai_writing_form.setFormAlignment(Qt.AlignmentFlag.AlignTop)

    dlg.writing_mode_combo = NonScrollComboBox()
    dlg.writing_mode_combo.add_option("Raw (no text cleanup)", "raw")
    dlg.writing_mode_combo.add_option("Clean (filler removal)", "clean", recommended=True)
    dlg.writing_mode_combo.add_option("Professional (formal tone)", "professional")
    dlg.writing_mode_combo.add_option("Casual (conversational)", "casual")
    dlg.writing_mode_combo.add_option("Bullet Points (structured list)", "bullets")
    ai_writing_form.addRow(
        dlg._field_label(
            "Writing Mode",
            "Determines how the engine reformats your dictation after transcription.",
        ),
        dlg.writing_mode_combo,
    )

    dlg.ollama_url_input = QLineEdit()
    dlg.ollama_url_input.setPlaceholderText("http://localhost:11434")
    ai_writing_form.addRow(
        dlg._field_label(
            "Ollama URL",
            "Address of your local Ollama instance. Only used when Formatting Engine is set to Ollama.",
        ),
        dlg.ollama_url_input,
    )

    dlg.ollama_model_input = QLineEdit()
    dlg.ollama_model_input.setPlaceholderText("qwen3.5:latest")
    ai_writing_form.addRow(
        dlg._field_label(
            "Ollama Model",
            "The model name pulled in Ollama to use for text formatting (e.g. llama3.2:1b).",
        ),
        dlg.ollama_model_input,
    )

    dlg.auto_stop_input = QLineEdit()
    dlg.auto_stop_input.setPlaceholderText("2.5")
    ai_writing_form.addRow(
        dlg._field_label(
            "Auto-stop Silence (s)",
            "Stops recording automatically after this many seconds of silence. Set 0 to disable.",
        ),
        dlg.auto_stop_input,
    )

    dlg._add_form_section(parent, ai_writing_form)


def build_audio_section(dlg, parent):
    """Audio section: noise suppression toggle, audio quality settings."""
    dlg._add_section(parent, "Audio", "Configure audio processing and noise handling")

    audio_form = QFormLayout()
    audio_form.setSpacing(8)
    audio_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    audio_form.setFormAlignment(Qt.AlignmentFlag.AlignTop)

    dlg.microphone_device_combo = NonScrollComboBox()
    dlg.microphone_device_combo.add_option("System default microphone", "", recommended=True)
    dlg.microphone_device_combo.setAccessibleName("Dictation microphone")
    audio_form.addRow(
        dlg._field_label(
            "Microphone",
            "Used for recording and microphone tests. System default follows your operating system's input choice.",
        ),
        dlg.microphone_device_combo,
    )
    dlg.microphone_device_status = QLabel("Input devices have not been checked.")
    dlg.microphone_device_status.setObjectName("FieldHint")
    dlg.microphone_device_status.setWordWrap(True)
    audio_form.addRow(dlg.microphone_device_status)
    dlg.microphone_refresh_btn = QPushButton("Refresh input devices")
    dlg.microphone_refresh_btn.clicked.connect(lambda: _refresh_microphones(dlg))
    audio_form.addRow(dlg.microphone_refresh_btn)
    if hasattr(dlg, "setup_requested"):
        microphone_test = QPushButton("Test selected microphone")
        microphone_test.setToolTip("Save the selected microphone and open its input test")
        microphone_test.clicked.connect(dlg._request_setup)
        audio_form.addRow(microphone_test)
    saved_microphone = dlg.config.get("microphone_device", "")
    if isinstance(saved_microphone, str) and saved_microphone:
        dlg.microphone_device_combo.add_option(
            f"{saved_microphone} (checking connection)", saved_microphone
        )
        dlg.microphone_device_combo.setCurrentIndex(
            dlg.microphone_device_combo.findData(saved_microphone)
        )
    _refresh_microphones(dlg)

    dlg.denoise_check = QCheckBox("Enable noise suppression")
    audio_form.addRow(
        dlg._field_label(
            "Noise Reduction",
            "Filters background noise before transcription. Helps in noisy environments but may slightly reduce accuracy.",
        ),
        dlg.denoise_check,
    )

    dlg._add_form_section(parent, audio_form)


def _refresh_microphones(dlg):
    """Enumerate input devices off the GUI thread; retain disconnected choices."""
    selected = dlg.microphone_device_combo.currentData()
    selected = selected if isinstance(selected, str) else ""
    dlg.microphone_refresh_btn.setEnabled(False)
    dlg.microphone_device_status.setText("Checking input devices…")

    def apply(result):
        names, error = result
        # Loading configuration may have changed the selection while discovery ran.
        wanted = dlg.microphone_device_combo.currentData()
        if wanted is None:
            wanted = selected
        dlg.microphone_device_combo.clear()
        dlg.microphone_device_combo.add_option("System default microphone", "", recommended=True)
        for name in names:
            dlg.microphone_device_combo.add_option(name, name)
        missing = bool(wanted and wanted not in names)
        if missing:
            dlg.microphone_device_combo.add_option(f"{wanted} (not connected)", wanted)
        index = dlg.microphone_device_combo.findData(wanted)
        dlg.microphone_device_combo.setCurrentIndex(max(0, index))
        dlg.microphone_device_status.setText(
            error
            or (
                "Saved microphone is not connected. Choose another input or reconnect it before recording."
                if missing
                else f"{len(names)} input devices found. Input quality still needs a microphone test."
            )
        )
        dlg.microphone_refresh_btn.setEnabled(True)

    completion = _SettingsCompletion(dlg, apply)

    def enumerate_devices():
        try:
            from audio.recorder import _get_sd

            sd = _get_sd()
            if sd is None:
                result = (
                    [],
                    "Audio device discovery is not ready. Wait a moment and refresh, or check your audio driver.",
                )
            else:
                names = sorted(
                    {
                        str(item["name"])
                        for item in sd.query_devices()
                        if item.get("max_input_channels", 0) > 0
                    }
                )
                result = (names, "")
        except Exception:
            result = (
                [],
                "Could not list input devices. System default is still available; check your audio device and refresh.",
            )
        try:
            completion.completed.emit(result)
        except RuntimeError:
            pass  # Settings was closed before discovery finished.

    threading.Thread(target=enumerate_devices, daemon=True, name="rota-device-list").start()


def build_per_app_section(dlg, parent):
    """Per-App settings section: override writing mode by application."""
    dlg._add_section(parent, "Per-App Overrides", "Customize settings for specific applications")

    per_app_form = QFormLayout()
    per_app_form.setSpacing(8)
    per_app_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    per_app_form.setFormAlignment(Qt.AlignmentFlag.AlignTop)

    dlg.per_app_list = QFrame()
    dlg.per_app_list.setObjectName("PerAppList")
    dlg.per_app_layout = QVBoxLayout(dlg.per_app_list)
    dlg.per_app_layout.setContentsMargins(12, 12, 12, 12)
    dlg.per_app_layout.setSpacing(8)
    per_app_form.addRow(
        dlg._field_label(
            "App Overrides",
            "Override writing mode and AI provider for specific apps. "
            "Overrides apply when Rota detects the foreground application.",
        ),
        dlg.per_app_list,
    )

    add_app_btn = QPushButton("+ Add Current Application")
    add_app_btn.setObjectName("PerAppAddBtn")
    add_app_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    add_app_btn.clicked.connect(lambda: _add_current_app_per_app(dlg))
    per_app_form.addRow("", add_app_btn)

    dlg._add_form_section(parent, per_app_form)


def _add_current_app_per_app(dlg):
    """Detect the currently focused app and add it to per-app config."""
    try:
        app_name = _detect_active_app()
        if not app_name:
            return
        _add_per_app_row(dlg, app_name, "clean", "auto")
        dlg._rebuild_per_app_list()
    except Exception:
        pass


def _detect_active_app() -> str:
    """Detect the currently active/focused application name using existing injection/app_detector."""
    try:
        from injection.app_detector import get_active_app

        ctx = get_active_app()
        if ctx and ctx.process_name:
            return ctx.process_name.lower().replace(".exe", "")
    except Exception:
        pass
    return ""


def _add_per_app_row(dlg, app_name: str, writing_mode: str, ai_provider: str):
    """Add a per-app override entry to the config."""
    per_app = dlg.config.get("per_app_config", {}).copy()
    per_app[app_name] = {
        "writing_mode": writing_mode,
        "ai_provider": ai_provider,
    }
    dlg.config.set("per_app_config", per_app)
    dlg._rebuild_per_app_list()


def build_appearance_section(dlg, parent):
    """Appearance section: font family, size, scope, preview, date display, history days."""
    dlg._add_section(parent, "Appearance", "Choose font and where it applies")

    font_form = QFormLayout()
    font_form.setSpacing(8)
    font_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    font_form.setFormAlignment(Qt.AlignmentFlag.AlignTop)

    dlg.font_family_combo = SmartComboBox()
    _all_fonts = sorted(QFontDatabase.families())
    for fam in _all_fonts:
        dlg.font_family_combo.add_option(fam, fam, recommended=(fam == "Segoe UI"))
    dlg.font_family_combo.currentIndexChanged.connect(dlg._update_font_preview)
    font_form.addRow(
        dlg._field_label("UI Font", "Choose from all fonts installed on this system."),
        dlg.font_family_combo,
    )

    dlg.font_size_spin = QSpinBox()
    dlg.font_size_spin.setRange(8, 36)
    dlg.font_size_spin.setValue(14)
    dlg.font_size_spin.setSuffix(" px")
    dlg.font_size_spin.valueChanged.connect(dlg._update_font_preview)
    font_form.addRow(
        dlg._field_label("Font Size", "Base font size. Affects body text throughout the UI."),
        dlg.font_size_spin,
    )

    dlg.font_scope_combo = NonScrollComboBox()
    dlg.font_scope_combo.add_option("Entire Application", "app", recommended=True)
    dlg.font_scope_combo.add_option("Main Window only", "main_window")
    dlg.font_scope_combo.add_option("History Text only", "history")
    dlg.font_scope_combo.add_option("Overlay Pill only", "overlay")
    font_form.addRow(
        dlg._field_label(
            "Apply Font To", "Choose which part of the interface uses the selected font."
        ),
        dlg.font_scope_combo,
    )

    dlg.font_preview_lbl = QLabel("The quick brown fox jumps over the lazy dog")
    dlg.font_preview_lbl.setObjectName("FontPreview")
    dlg.font_preview_lbl.setWordWrap(True)
    font_form.addRow(QLabel("Preview"), dlg.font_preview_lbl)

    dlg.date_display_combo = NonScrollComboBox()
    dlg.date_display_combo.add_option(
        "Relative (Today, Yesterday, etc.)", "relative", recommended=True
    )
    dlg.date_display_combo.add_option("Absolute (2025-01-15 style)", "absolute")
    font_form.addRow(
        dlg._field_label("Date Display", "How dates appear in the History panel."),
        dlg.date_display_combo,
    )

    dlg.history_days_combo = NonScrollComboBox()
    dlg.history_days_combo.add_option("Today only", 1)
    dlg.history_days_combo.add_option("Today + Yesterday (2 days)", 2, recommended=True)
    dlg.history_days_combo.add_option("Last 7 days", 7)
    dlg.history_days_combo.add_option("Last 30 days", 30)
    dlg.history_days_combo.add_option("All time", 0)
    font_form.addRow(
        dlg._field_label("History Shown", "How many days of saved dictation to show in History."),
        dlg.history_days_combo,
    )

    dlg.reduced_motion_check = QCheckBox("Reduce interface motion")
    font_form.addRow(
        dlg._field_label(
            "Motion", "Show final values without decorative count or chart animations."
        ),
        dlg.reduced_motion_check,
    )
    dlg.show_rota_bar_check = QCheckBox("Show the logo when idle")
    dlg.show_rota_bar_check.setChecked(False)
    font_form.addRow(
        dlg._field_label(
            "Rota Bar", "Turn off to show the bar only during dictation and its result."
        ),
        dlg.show_rota_bar_check,
    )
    dlg._add_form_section(parent, font_form)


def _hotkey_display_name(hotkey_str: str) -> str:
    """Convert internal hotkey string to user-friendly display name."""
    if not hotkey_str:
        return "Tab"
    parts = hotkey_str.lower().split("+")
    display_parts = []
    for p in parts:
        if p == "mouse_middle":
            display_parts.append("Middle click")
        elif p in {"alt_l", "alt_r"}:
            display_parts.append("Left Alt" if p == "alt_l" else "Right Alt")
        elif p in {"ctrl_l", "ctrl_r"}:
            display_parts.append("Left Ctrl" if p == "ctrl_l" else "Right Ctrl")
        elif p in ("ctrl", "shift", "alt", "meta"):
            display_parts.append(p.capitalize())
        elif p.startswith("f") and p[1:].isdigit():
            display_parts.append(p.upper())
        elif len(p) == 1:
            display_parts.append(p.upper())
        else:
            display_parts.append(p.capitalize())
    return "+".join(display_parts) if display_parts else hotkey_str


def _start_settings_hotkey_capture(dlg):
    """Start hotkey capture from settings window."""
    dlg.hotkey_record_btn.setEnabled(False)
    dlg.hotkey_record_btn.setText("Listening...")
    dlg.hotkey_status.setText("Press your desired key combination now")
    dlg.hotkey_status.setObjectName("StatusOk")
    dlg.hotkey_status.setVisible(True)

    def _done(result):
        hotkey, error = result
        if error:
            dlg.hotkey_status.setText(f"Error: {error}")
            dlg.hotkey_status.setObjectName("StatusError")
        elif hotkey:
            dlg.pending_hotkey = hotkey
            dlg.activation_shortcut_label.setText(_hotkey_display_name(hotkey))
            dlg.hotkey_display.setText(_hotkey_display_name(hotkey))
            dlg.hotkey_status.setText(f"Save to apply {_hotkey_display_name(hotkey)}")
            dlg.hotkey_status.setObjectName("StatusOk")
        else:
            dlg.hotkey_status.setText("Cancelled.")
            dlg.hotkey_status.setObjectName("FieldHint")
        dlg.hotkey_record_btn.setEnabled(True)
        dlg.hotkey_record_btn.setText("Record shortcut")

    completion = _SettingsCompletion(dlg, _done)

    def _capture():
        try:
            from plat import get_hotkey_handler

            result = (get_hotkey_handler().capture_hotkey(timeout=8.0), "")
        except Exception as exc:
            result = (None, str(exc))
        try:
            completion.completed.emit(result)
        except RuntimeError:
            pass  # Settings closed while waiting for a key.

    threading.Thread(target=_capture, daemon=True).start()
