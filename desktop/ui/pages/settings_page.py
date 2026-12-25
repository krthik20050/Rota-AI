"""
Rota AI — In-App Settings Page
===============================
Embedded in MainWindow's QStackedWidget so settings open inside the app
instead of a separate modal dialog. Reuses the same section builders
from _settings_sections.py.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from ui.pages._settings_sections import (
    build_api_keys_section,
    build_appearance_section,
    build_audio_section,
    build_formatting_section,
    build_per_app_section,
    build_recording_section,
    build_shortcuts_section,
    build_system_section,
    build_text_formatting_section,
)
from ui.styles.tokens import COLORS


class SettingsPage(QWidget):
    """Settings page embedded in the main window — no separate dialog needed.

    Implements the same ``dlg`` interface that ``_settings_sections.py`` helpers
    expect (``_add_section``, ``_add_form_section``, ``_field_label``, etc.)
    so the existing section builders work without modification.
    """

    setup_requested = Signal()

    def __init__(self, config, on_save=None, on_back=None, parent=None):
        super().__init__(parent)
        self.config = config
        self._save_callback = on_save
        self._back_callback = on_back

        self._init_ui()

    def _init_ui(self):
        # Root layout — fills the page
        main_lay = QVBoxLayout(self)
        main_lay.setContentsMargins(16, 14, 16, 12)
        from ui.components.landscape import Landscape

        main_lay.addWidget(Landscape("Settings"))
        main_lay.setSpacing(0)

        # Inherit shared controls; page-specific structure uses shared tokens.
        self.setStyleSheet(f"""
            QPushButton, QTabBar, QLabel#HotkeyPill {{ font-size: 15px; }}
            QLabel#SettingsPageTitle {{ font-size: 24px; font-weight: 600; color: {COLORS["text_primary"]}; }}
            QLabel#SectionTitle {{ font-size: 18px; font-weight: 600; color: {COLORS["text_primary"]}; }}
            QLabel#SectionDesc, QLabel#FieldDesc, QLabel#FieldHint {{ color: {COLORS["text_secondary"]}; font-size: 13px; }}
            QLabel#FieldLabel {{ color: {COLORS["text_primary"]}; font-size: 16px; font-weight: 600; }}
            QFrame#SettingsPageSection {{ background: transparent; border:none; border-bottom:1px solid #625e52; }}
            QPushButton#SettingsSaveBtn {{ background: {COLORS["accent"]}; color: #191a17; border: 1px solid transparent; padding: 6px 16px; border-radius: 8px; }}
            QPushButton#SettingsSaveBtn:hover {{ background: #D0EFE8; }}
            QPushButton#SettingsSaveBtn:focus {{ border: 2px solid #519584; }}
            QPushButton#SettingsSaveBtn:pressed {{ background: #94C8BC; }}
            QTabBar {{ border: none; background: {COLORS["background"]}; }}
            QTabBar::tab {{ border: none; background: transparent; color: {COLORS["text_secondary"]}; padding: 8px 12px; border-bottom: 2px solid transparent; }}
            QTabBar::tab:selected {{ color:#191a17;background:#f8eacf;border-radius:6px; }}
            QTabBar::tab:!selected:hover, QTabBar::tab:!selected:focus {{ background: {COLORS["surface_hover"]}; }}
            QComboBox, QFontComboBox, QLineEdit, QSpinBox {{ background: {COLORS["input"]}; padding: 6px 10px; min-height: 20px; }}
            QComboBox {{ padding-right: 32px; }}
            QLabel#HotkeyPill {{ background: {COLORS["input"]}; border: 1px solid {COLORS["border_strong"]}; padding: 4px 12px; }}
        """)

        # ── Header bar ────────────────────────────────────────────────
        header = QFrame()
        header.setObjectName("SettingsPageHeader")
        header.setMinimumHeight(42)
        header_lay = QHBoxLayout(header)
        header_lay.setContentsMargins(0, 4, 0, 0)
        header_lay.setSpacing(8)

        self._back_btn = QPushButton("Back")
        self._back_btn.setObjectName("SettingsBackBtn")
        self._back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if self._back_callback:
            self._back_btn.clicked.connect(self._back_callback)

        header_lay.addStretch()

        header_lay.addWidget(self._back_btn)
        self._save_btn = QPushButton("Save changes")
        self._save_btn.setObjectName("SettingsSaveBtn")
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.clicked.connect(self._on_save_clicked)
        header_lay.addWidget(self._save_btn)

        self._category_tabs = QTabBar()
        self._category_tabs.setAccessibleName("Settings categories")
        self._category_tabs.setDrawBase(False)
        self._category_tabs.setExpanding(False)
        self._category_tabs.setUsesScrollButtons(True)
        self._category_tabs.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        tabs = QHBoxLayout()
        tabs.setContentsMargins(0, 6, 0, 0)
        tabs.addWidget(self._category_tabs)
        main_lay.addLayout(tabs)
        self._category_stack = QStackedWidget()
        main_lay.addWidget(self._category_stack, 1)
        main_lay.addWidget(header)
        categories = (
            ("Dictation", (build_recording_section, build_audio_section)),
            ("Writing", (build_formatting_section, build_text_formatting_section)),
            ("Connections", (build_api_keys_section,)),
            ("Applications", (build_per_app_section,)),
            ("Appearance", (build_appearance_section,)),
            ("System", (build_system_section, build_shortcuts_section)),
        )
        # Instantiate every control once so hidden categories load/save normally.
        for name, builders in categories:
            self._category_tabs.addTab(name)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            content = QWidget()
            content.setObjectName("PageContent")
            layout = QVBoxLayout(content)
            layout.setContentsMargins(6, 6, 6, 16)
            layout.setSpacing(12)
            for builder in builders:
                builder(self, layout)
            layout.addStretch()
            scroll.setWidget(content)
            self._category_stack.addWidget(scroll)
        self._scroll_area = self._category_stack.widget(0)
        self._category_tabs.currentChanged.connect(self._category_stack.setCurrentIndex)
        for control in self.findChildren(QWidget):
            if (
                control.inherits("QLineEdit")
                or control.inherits("QComboBox")
                or control.inherits("QSpinBox")
            ):
                label = control.parentWidget().layout()
                if label and hasattr(label, "labelForField"):
                    field = label.labelForField(control)
                    if field:
                        text = field.findChild(QLabel, "FieldLabel")
                        if text:
                            control.setAccessibleName(text.text())

    # ──────────────────────────────────────────────────────────────────
    # Section builder helpers (same interface as SettingsWindow)
    # ──────────────────────────────────────────────────────────────────

    def _add_section(self, parent, title, description):
        section_lay = QVBoxLayout()
        section_lay.setSpacing(4)

        title_label = QLabel(title)
        title_label.setObjectName("SectionTitle")
        section_lay.addWidget(title_label)

        if description:
            desc_label = QLabel(description)
            desc_label.setObjectName("SectionDesc")
            section_lay.addWidget(desc_label)

        parent.addLayout(section_lay)

    def _add_form_section(self, parent, form):
        form.setVerticalSpacing(8)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        section = QFrame()
        section.setObjectName("SettingsPageSection")
        section_lay = QVBoxLayout(section)
        section_lay.setContentsMargins(6, 6, 6, 12)
        section_lay.addLayout(form)
        parent.addWidget(section)

    def _field_label(self, title: str, description: str = "") -> QWidget:
        w = QWidget()
        w.setMinimumWidth(280)
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("FieldLabel")
        lay.addWidget(t)
        if description:
            d = QLabel(description)
            d.setObjectName("FieldDesc")
            d.setWordWrap(True)
            lay.addWidget(d)
        return w

    def _update_font_preview(self):
        """Update the font preview — matches SettingsWindow interface."""
        if hasattr(self, "font_preview_lbl") and hasattr(self, "font_family_combo"):
            from PySide6.QtGui import QFont

            fam = self.font_family_combo.currentData() or "Segoe UI"
            sz = self.font_size_spin.value()
            self.font_preview_lbl.setFont(QFont(fam, sz))

    def _rebuild_per_app_list(self):
        """Rebuild per-app override rows — matches SettingsWindow interface."""
        if not hasattr(self, "per_app_layout"):
            return
        # Clear existing rows
        while self.per_app_layout.count():
            item = self.per_app_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        per_app = self.config.get("per_app_config", {})
        if not per_app:
            empty_lbl = QLabel("No app overrides configured yet. Click below to add one.")
            empty_lbl.setObjectName("FieldHint")
            self.per_app_layout.addWidget(empty_lbl)
            return

        for app_name, settings in per_app.items():
            row = QFrame()
            row.setObjectName("PerAppRow")
            row_lay = QHBoxLayout(row)
            row_lay.setContentsMargins(12, 8, 12, 8)
            row_lay.setSpacing(8)

            app_label = QLabel(f"<b>{app_name}</b>")
            row_lay.addWidget(app_label, 1)

            mode = settings.get("writing_mode", "clean")
            mode_lbl = QLabel(f"mode: {mode}")
            row_lay.addWidget(mode_lbl)

            provider = settings.get("ai_provider", "auto")
            prov_lbl = QLabel(f"AI: {provider}")
            row_lay.addWidget(prov_lbl)

            del_btn = QPushButton("✕")
            del_btn.setFixedSize(22, 22)
            del_btn.setAccessibleName(f"Remove override for {app_name}")
            del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            del_btn.clicked.connect(lambda _checked, a=app_name: self._remove_per_app(a))
            row_lay.addWidget(del_btn)

            self.per_app_layout.addWidget(row)

    def _remove_per_app(self, app_name: str):
        """Remove a per-app override entry."""
        per_app = self.config.get("per_app_config", {}).copy()
        if app_name in per_app:
            del per_app[app_name]
            self.config.set("per_app_config", per_app)
            self._rebuild_per_app_list()

    def _load_config(self):
        """Load current config values into all widgets — same as SettingsWindow._load_config."""
        import os

        conf = self.config.config

        self.gemini_key_input.setText(
            conf.get("gemini_api_key", "") or os.environ.get("GEMINI_API_KEY", "")
        )
        self.groq_key_input.setText(
            conf.get("groq_api_key", "") or os.environ.get("GROQ_API_KEY", "")
        )

        self.pending_hotkey = conf.get("hotkey", "f9")
        self.hotkey_status.hide()
        if hasattr(self, "hotkey_display"):
            from ui.pages._settings_sections import _hotkey_display_name

            self.hotkey_display.setText(_hotkey_display_name(conf.get("hotkey", "f9")))

        mode = conf.get("hotkey_mode", "hold")
        idx = self.hotkey_mode_combo.findData(mode)
        self.hotkey_mode_combo.setCurrentIndex(idx if idx >= 0 else 0)

        idx = self.speech_language_combo.findData(conf.get("speech_language", "en"))
        self.speech_language_combo.setCurrentIndex(max(idx, 0))
        model = conf.get("model_size", "base.en")
        idx = self.model_size_combo.findData(model)
        self.model_size_combo.setCurrentIndex(idx if idx >= 0 else 2)

        self.spelling_check.setChecked(conf.get("cloud_spelling_hints", False))
        self.live_cleanup_check.setChecked(conf.get("live_cleanup_enabled", False))
        self.ai_enabled_check.setChecked(conf.get("ai_enabled", True))
        self.startup_check.setChecked(conf.get("startup_enabled", False))

        writing_mode = conf.get("writing_mode", "clean")
        idx = self.writing_mode_combo.findData(writing_mode)
        self.writing_mode_combo.setCurrentIndex(idx if idx >= 0 else 1)

        self.ollama_url_input.setText(conf.get("ollama_url", "http://localhost:11434"))
        self.ollama_model_input.setText(conf.get("ollama_model", "llama3.2:1b"))
        self.auto_stop_input.setText(str(conf.get("auto_stop_silence_s", 2.5)))

        quality = conf.get("transcription_quality", "balanced")
        q_idx = self.quality_combo.findData(quality)
        self.quality_combo.setCurrentIndex(q_idx if q_idx >= 0 else 1)

        threads = int(conf.get("cpu_threads", 0))
        t_idx = self.cpu_threads_combo.findData(threads)
        self.cpu_threads_combo.setCurrentIndex(t_idx if t_idx >= 0 else 0)

        self.live_feedback_check.setChecked(conf.get("live_transcription_enabled", True))
        self.denoise_check.setChecked(conf.get("denoise_enabled", False))
        microphone = conf.get("microphone_device", "") or ""
        mic_idx = self.microphone_device_combo.findData(microphone)
        if mic_idx < 0:
            self.microphone_device_combo.add_option(f"{microphone} (not connected)", microphone)
            mic_idx = self.microphone_device_combo.findData(microphone)
        self.microphone_device_combo.setCurrentIndex(max(0, mic_idx))

        ai_prov = conf.get("ai_provider", "auto")
        ai_idx = self.ai_provider_combo.findData(ai_prov)
        self.ai_provider_combo.setCurrentIndex(ai_idx if ai_idx >= 0 else 0)

        bg_aud = conf.get("bg_audio_control", "pause")
        bg_idx = self.bg_audio_combo.findData(bg_aud)
        self.bg_audio_combo.setCurrentIndex(bg_idx if bg_idx >= 0 else 2)

        font_fam = conf.get("ui_font_family", "Segoe UI")
        font_sz = int(conf.get("ui_font_size", 14))
        f_idx = self.font_family_combo.findData(font_fam)
        self.font_family_combo.setCurrentIndex(f_idx if f_idx >= 0 else 0)
        self.font_size_spin.setValue(font_sz)
        self._update_font_preview()

        font_scope = conf.get("ui_font_scope", "app")
        fs_idx = self.font_scope_combo.findData(font_scope)
        self.font_scope_combo.setCurrentIndex(fs_idx if fs_idx >= 0 else 0)

        date_disp = conf.get("date_display", "relative")
        dd_idx = self.date_display_combo.findData(date_disp)
        self.date_display_combo.setCurrentIndex(dd_idx if dd_idx >= 0 else 0)

        history_days = int(conf.get("history_days", 2))
        hd_idx = self.history_days_combo.findData(history_days)
        self.history_days_combo.setCurrentIndex(hd_idx if hd_idx >= 0 else 1)

        self.reduced_motion_check.setChecked(conf.get("reduced_motion", False))
        self.show_rota_bar_check.setChecked(conf.get("show_rota_bar", False))
        if hasattr(self, "activation_shortcut_label"):
            self.activation_shortcut_label.setText(_hotkey_display_name(conf.get("hotkey", "f9")))
        self._rebuild_per_app_list()

    # ──────────────────────────────────────────────────────────────────
    # Save logic
    # ──────────────────────────────────────────────────────────────────

    def _save_config(self):
        """Save current widget values to the config (same as SettingsWindow._save_and_close)."""
        import os

        gemini_key = self.gemini_key_input.text().strip()
        groq_key = self.groq_key_input.text().strip()
        self.config.set("gemini_api_key", gemini_key)
        self.config.set("groq_api_key", groq_key)
        if gemini_key:
            os.environ["GEMINI_API_KEY"] = gemini_key
        if groq_key:
            os.environ["GROQ_API_KEY"] = groq_key

        self.config.set("hotkey", self.pending_hotkey)
        self.config.set("hotkey_mode", self.hotkey_mode_combo.currentData())
        self.config.set("speech_language", self.speech_language_combo.currentData())
        self.config.set("model_size", self.model_size_combo.currentData())
        self.config.set("cloud_spelling_hints", self.spelling_check.isChecked())
        self.config.set("live_cleanup_enabled", self.live_cleanup_check.isChecked())
        self.config.set("ai_enabled", self.ai_enabled_check.isChecked())
        self.config.set("ai_provider", self.ai_provider_combo.currentData())
        self.config.set("bg_audio_control", self.bg_audio_combo.currentData())
        self.config.set("startup_enabled", self.startup_check.isChecked())
        self.config.set("writing_mode", self.writing_mode_combo.currentData())
        self.config.set("ollama_url", self.ollama_url_input.text().strip())
        self.config.set("ollama_model", self.ollama_model_input.text().strip())
        try:
            self.config.set("auto_stop_silence_s", float(self.auto_stop_input.text().strip()))
        except ValueError:
            self.config.set("auto_stop_silence_s", 2.5)

        self.config.set("transcription_quality", self.quality_combo.currentData())
        self.config.set("cpu_threads", self.cpu_threads_combo.currentData())
        self.config.set("live_transcription_enabled", self.live_feedback_check.isChecked())

        self.config.set("ui_font_family", self.font_family_combo.currentData() or "Segoe UI")
        self.config.set("ui_font_size", self.font_size_spin.value())
        self.config.set("ui_font_scope", self.font_scope_combo.currentData() or "app")
        self.config.set("date_display", self.date_display_combo.currentData() or "relative")
        hd = self.history_days_combo.currentData()
        self.config.set("history_days", hd if hd is not None else 2)

        self.config.set("denoise_enabled", self.denoise_check.isChecked())
        self.config.set("microphone_device", self.microphone_device_combo.currentData() or "")
        self.config.set("auto_backup_enabled", True)
        self.config.set("reduced_motion", self.reduced_motion_check.isChecked())
        self.config.set("show_rota_bar", self.show_rota_bar_check.isChecked())

        self.config.save()

    def _request_setup(self):
        """Use the displayed microphone for the explicit diagnostic action."""
        self.config.set("microphone_device", self.microphone_device_combo.currentData() or "")
        try:
            self.config.save()
        except Exception:
            self.microphone_device_status.setText(
                "Could not save the selected microphone. Check configuration access before testing."
            )
            return
        self.setup_requested.emit()

    def _on_save_clicked(self):
        """Save settings, then invoke the save callback and navigate back."""
        try:
            self._save_config()
        except Exception:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(
                self,
                "Couldn't save settings",
                "Check that Rota can write its configuration, then try again.",
            )
            return
        if self._save_callback:
            self._save_callback()
