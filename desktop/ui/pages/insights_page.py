from __future__ import annotations

import re
import time
from difflib import SequenceMatcher
from html import escape

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.pages._insights_helpers import _FastInfoLabel, build_drill_slide
from ui.pages._insights_updater import update_advanced_coaching as _do_advanced_coaching
from ui.pages._insights_updater import update_from_dashboard as _do_update
from ui.styles.tokens import COLORS

CLR_ACCENT = COLORS["accent"]
CLR_BORDER = COLORS["border"]
CLR_CARD = COLORS["surface"]
CLR_TEXT_PRIMARY = COLORS["text_primary"]
CLR_TEXT_SECONDARY = COLORS["text_secondary"]
CLR_TEXT_MUTED = COLORS["text_tertiary"]


def comparison_markup(raw: str, final: str) -> tuple[str, str]:
    """Mark edits within bounded excerpts. Treat dictated markup as literal text."""

    def tokens(value):
        return re.findall(r"\w+|\s+|[^\w\s]", value[:220])

    def render(parts, edited, color):
        text = escape("".join(parts))
        if edited and text.strip():
            text = re.sub(
                r"\S+",
                lambda m: f'<span style="background-color:{color};color:#f5f3ef">{m[0]}</span>',
                text,
            )
        return text.replace("\n", "<br>")

    before, after = tokens(raw), tokens(final)
    left, right = [], []
    for tag, a, b, c, d in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        left.append(render(before[a:b], tag != "equal", "#544338"))
        right.append(render(after[c:d], tag != "equal", "#22544F"))
    return (
        "".join(left) + ("…" if len(raw) > 220 else ""),
        "".join(right) + ("…" if len(final) > 220 else ""),
    )


class InsightsPage(QWidget):
    def __init__(self, config, history_db, session_store=None, parent=None):
        super().__init__(parent)
        self.config = config
        self.history_db = history_db
        self.session_store = session_store

        self._insights_targets = [0, 0, 0, 0]
        self._insights_anim_start = 0.0
        self._insights_anim_duration = 0.35
        self._insights_anim_timer = QTimer(self)
        self._insights_anim_timer.setInterval(14)
        self._insights_anim_timer.timeout.connect(self._insights_tick)

        self._setup_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _setup_ui(self):
        page_lay = QVBoxLayout(self)
        from ui.components.landscape import Landscape

        page_lay.setContentsMargins(16, 14, 16, 20)
        page_lay.setSpacing(12)
        page_lay.addWidget(Landscape("Insights"))
        self.segmented_control = QFrame()
        self.segmented_control.setObjectName("SegmentedControl")
        seg_lay = QHBoxLayout(self.segmented_control)
        seg_lay.setContentsMargins(4, 4, 4, 4)
        seg_lay.setSpacing(4)

        self.btn_usage = QPushButton("Usage")
        self.btn_usage.setObjectName("TabToggleBtn")
        self.btn_usage.setCheckable(True)
        self.btn_usage.setChecked(True)
        self.btn_usage.setCursor(Qt.CursorShape.PointingHandCursor)

        self.btn_speech = QPushButton("Speech")
        self.btn_speech.setObjectName("TabToggleBtn")
        self.btn_speech.setCheckable(True)
        self.btn_speech.setCursor(Qt.CursorShape.PointingHandCursor)

        self.btn_compare = QPushButton("Your words")
        self.btn_compare.setObjectName("TabToggleBtn")
        self.btn_compare.setCheckable(True)
        self.btn_compare.clicked.connect(self.show_comparison)
        seg_lay.addWidget(self.btn_compare)
        seg_lay.addWidget(self.btn_usage)
        seg_lay.addWidget(self.btn_speech)
        seg_lay.addStretch()

        self.btn_usage.clicked.connect(self._show_usage_tab)
        self.btn_speech.clicked.connect(self._show_speech_tab)
        page_lay.addWidget(self.segmented_control)
        self.segmented_control.setStyleSheet("""
            QFrame#SegmentedControl {border-bottom: 1px solid #393837;}
            QPushButton#TabToggleBtn {background:transparent; border:none; border-bottom:2px solid transparent; border-radius:0; padding:8px 12px; color:#bbb9b6;}
            QPushButton#TabToggleBtn:checked {background:#f8eacf;color:#191a17;border-radius:6px;}
            QPushButton#TabToggleBtn:hover, QPushButton#TabToggleBtn:focus {background:#343434; color:#f5f3ef;}
        """)

        self.insights_stack = QStackedWidget()
        self.insights_stack.setStyleSheet("background: transparent;")
        self.insights_stack.addWidget(self._build_usage_tab())
        self.insights_stack.addWidget(self._build_speech_tab())
        self.insights_stack.addWidget(self._comparison())
        self.show_comparison()
        page_lay.addWidget(self.insights_stack, 1)
        self._update_tab_btn_styles()

    def _section_title_row(self, text: str, tooltip: str = "") -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(5)
        lbl = QLabel(text)
        lbl.setObjectName("SectionTitle")
        row.addWidget(lbl)
        if tooltip:
            info = _FastInfoLabel(tooltip)
            info.setFixedSize(16, 16)
            row.addWidget(info)
        row.addStretch()
        return row

    def _stat_card(self, title: str, value: str, tooltip: str = ""):
        card = QFrame()
        card.setObjectName("StatCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(6)
        title_row = QHBoxLayout()
        title_row.setSpacing(5)
        t = QLabel(title)
        t.setObjectName("StatTitle")
        title_row.addWidget(t)
        if tooltip:
            info = _FastInfoLabel(tooltip)
            info.setFixedSize(16, 16)
            title_row.addWidget(info)
        title_row.addStretch()
        v = QLabel(value)
        v.setObjectName("StatValue")
        lay.addLayout(title_row)
        lay.addWidget(v)
        card.value_label = v
        return card

    def _build_usage_tab(self):
        from ui.pages._insights_usage_tab import build_usage_tab

        return build_usage_tab(self)

    def _build_speech_tab(self):
        from ui.pages._insights_speech_tab import build_speech_tab

        return build_speech_tab(self)

    def _build_drill_slide(self, icon, title, subtitle, drill, metric_name, metric_value, target):
        return build_drill_slide(
            self, icon, title, subtitle, drill, metric_name, metric_value, target
        )

    # ------------------------------------------------------------------
    # Carousel navigation
    # ------------------------------------------------------------------

    def _carousel_prev(self):
        if not hasattr(self, "drill_carousel"):
            return
        idx = self.drill_carousel.currentIndex()
        new_idx = (idx - 1) % self.drill_carousel.count()
        self.drill_carousel.setCurrentIndex(new_idx)
        if hasattr(self, "carousel_page_lbl"):
            self.carousel_page_lbl.setText(f"{new_idx + 1} / {self.drill_carousel.count()}")

    def _carousel_next(self):
        if not hasattr(self, "drill_carousel"):
            return
        idx = self.drill_carousel.currentIndex()
        new_idx = (idx + 1) % self.drill_carousel.count()
        self.drill_carousel.setCurrentIndex(new_idx)
        if hasattr(self, "carousel_page_lbl"):
            self.carousel_page_lbl.setText(f"{new_idx + 1} / {self.drill_carousel.count()}")

    # ------------------------------------------------------------------
    # Tab switching
    # ------------------------------------------------------------------

    def _comparison(self):
        from ui.components.hub import label, section

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(20)
        layout.addWidget(label("Latest dictation", "SectionHeading"))
        pair = QHBoxLayout()
        pair.setSpacing(16)
        layout.addLayout(pair)
        self.examples = []
        for title in ("Original", "Final text"):
            frame, body = section()
            frame.setObjectName("Ledger")
            body.setContentsMargins(8, 10, 12, 18)
            body.addWidget(label(title, "DateHeading"))
            example = label("", "BannerBody")
            example.setTextFormat(Qt.TextFormat.RichText)
            example.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            body.addWidget(example)
            body.addStretch()
            frame.setMinimumHeight(160)
            pair.addWidget(frame, 1)
            self.examples.append(example)
        self.observation = label("", "SectionHeading")
        self.guidance = label("")
        row = QHBoxLayout()
        row.addWidget(self.observation, 1)
        history = QPushButton("View in history")
        history.clicked.connect(lambda: self.window()._select_page("history"))
        row.addWidget(history)
        layout.addLayout(row)
        layout.addWidget(self.guidance)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        return scroll

    def show_comparison(self):
        self.insights_stack.setCurrentIndex(2)
        self.btn_usage.setChecked(False)
        self.btn_speech.setChecked(False)
        self.btn_compare.setChecked(True)
        self.refresh_comparison()

    def refresh_comparison(self):
        entries = self.history_db.get_entries() if self.history_db else []
        if not isinstance(entries, list | tuple) or not entries:
            self.examples[0].setText("Your first transcript will appear here.")
            self.examples[1].setText("Compare it with the result after dictating.")
            self.observation.setText("Start with a familiar name")
            self.guidance.setText("Add its spelling to Dictionary, then try a sentence using it.")
            return
        raw = entries[0][2] or ""
        final = entries[0][3] or raw
        for field, value in zip(self.examples, comparison_markup(raw, final), strict=True):
            field.setText(value)
        if raw == final:
            title = "No changes to the transcript"
            tip = (
                "If a name sounds right but looks wrong, add the preferred spelling to Dictionary."
            )
        elif re.search(r"(?m)^\s*[-•*] ", final) and not re.search(r"(?m)^\s*[-•*] ", raw):
            title = "Formatted as a list"
            tip = (
                "Check that each item appears on its own line. Open History to review longer lists."
            )
        elif re.findall(r"\w+", raw.casefold()) == re.findall(r"\w+", final.casefold()):
            title = "Punctuation, spacing or case changed"
            tip = "The words are in the same order. Open History for the full dictation."
        else:
            title = "Wording changed"
            tip = "Check names and numbers above. For a recurring mistake, save the exact replacement in Snippets under Corrections."
        self.observation.setText(title)
        self.guidance.setText(tip)

    def _show_usage_tab(self):
        self.btn_usage.setChecked(True)
        self.btn_speech.setChecked(False)
        self.insights_stack.setCurrentIndex(0)
        self._update_tab_btn_styles()

    def _show_speech_tab(self):
        self.btn_usage.setChecked(False)
        self.btn_speech.setChecked(True)
        self.insights_stack.setCurrentIndex(1)
        self._update_tab_btn_styles()

    def _update_tab_btn_styles(self):
        self.btn_compare.setChecked(self.insights_stack.currentIndex() == 2)
        self.btn_usage.style().polish(self.btn_usage)
        self.btn_speech.style().polish(self.btn_speech)

    # ------------------------------------------------------------------
    # Animation
    # ------------------------------------------------------------------

    def animate_entry(self):
        self.refresh_comparison()
        self._insights_anim_timer.stop()
        reduced = bool(self.config.get("reduced_motion", False)) if self.config else False
        if hasattr(self, "_insights_speedometer"):
            self._insights_speedometer.reduced_motion = reduced
        if hasattr(self, "trend_chart"):
            self.trend_chart.reduced_motion = reduced
        if reduced:
            self._insights_anim_start = time.monotonic() - self._insights_anim_duration
            self._insights_tick()
            if hasattr(self, "_insights_speedometer"):
                self._insights_speedometer.set_value_animated(getattr(self, "_last_today_words", 0))
            if hasattr(self, "trend_chart"):
                self.trend_chart.setTrendData(
                    getattr(self, "_trend_labels", []),
                    getattr(self, "_trend_wpm", []),
                    getattr(self, "_trend_clarity", []),
                )
            return
        if hasattr(self, "total_words_card"):
            self.total_words_card.value_label.setText("0")
        if hasattr(self, "wpm_card"):
            self.wpm_card.value_label.setText("0")
        if hasattr(self, "session_card"):
            self.session_card.value_label.setText("0")
        if hasattr(self, "streak_card"):
            self.streak_card.value_label.setText("0 days")
        words = getattr(self, "_last_today_words", 0)
        if hasattr(self, "_insights_speedometer"):
            self._insights_speedometer.set_value_animated(words, duration=1400)
        if hasattr(self, "trend_chart"):
            labels = getattr(self, "_trend_labels", [])
            wpm = getattr(self, "_trend_wpm", [])
            clarity = getattr(self, "_trend_clarity", [])
            self.trend_chart.setTrendDataAnimated(labels, wpm, clarity)
        self._insights_anim_start = time.monotonic()
        self._insights_anim_timer.start()

    def _insights_tick(self):
        elapsed = time.monotonic() - self._insights_anim_start
        t = min(1.0, elapsed / self._insights_anim_duration)
        ease = 1.0 - (1.0 - t) ** 3
        if t >= 1.0:
            self._insights_anim_timer.stop()
        words, wpm, lifetime, streak = self._insights_targets
        if hasattr(self, "total_words_card"):
            self.total_words_card.value_label.setText(f"{int(words * ease):,}")
        if hasattr(self, "wpm_card"):
            self.wpm_card.value_label.setText(str(int(wpm * ease)))
        if hasattr(self, "session_card"):
            self.session_card.value_label.setText(f"{int(lifetime * ease):,}")
        if hasattr(self, "streak_card"):
            sv = int(streak * ease)
            self.streak_card.value_label.setText(f"{sv} {'day' if sv == 1 else 'days'}")

    def tick(self):
        self._insights_tick()

    # ------------------------------------------------------------------
    # Public API — called by MainWindow
    # ------------------------------------------------------------------

    def update_from_dashboard(self, words_or_dashboard, wpm=None):
        """Update all InsightsPage widgets from a dashboard dict or raw values."""
        _do_update(self, words_or_dashboard, wpm)

    def _update_advanced_coaching(self, adv: dict):
        """Update advanced speech coaching widgets from the coaching dict."""
        _do_advanced_coaching(self, adv)

    def update_insight(self, summary: str, suggestion: str, clarity: float, conciseness: float):
        """Update the latest session insight text."""
        if hasattr(self, "_insight_text") and summary:
            self._insight_text.setText(summary)
        if hasattr(self, "_suggestion_text") and suggestion:
            self._suggestion_text.setText(f"💡 {suggestion}")
            self._suggestion_text.setVisible(True)
