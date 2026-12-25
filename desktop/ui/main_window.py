"""Rota native Hub: activation, history, personalization and settings."""

from __future__ import annotations

import sys

import structlog
from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.components.hub import action_icon, navigation_icon, rota_mark
from ui.components.landscape import HelpPage
from ui.overlay.animation_utils import (
    apply_dwm_transparency,
    clear_window_region,
    set_pill_window_region,
)
from ui.pages.dictionary_page import DictionaryPage
from ui.pages.history_page import HistoryPage
from ui.pages.home_page import HomePage
from ui.pages.insights_page import InsightsPage
from ui.pages.settings_page import SettingsPage
from ui.pages.snippets_page import SnippetsPage
from ui.styles.main_window_qss import (
    CLR_ACCENT,
    CLR_BASE,
    CLR_ERROR,
    CLR_WARNING,
    RADIUS_CONTAINER,
    ROTA_QSS,
    SIDEBAR_W,
)
from utils.window_effects import apply_blur, apply_win11_rounded_corners

# ── Rounded corner radius (matches RADIUS_CONTAINER from QSS tokens) ──
_VISUAL_MARGIN = 0  # px — zero gap between window edge and container
_ROUNDED_RADIUS = int(RADIUS_CONTAINER.rstrip("px")) + _VISUAL_MARGIN  # 18 + 0 = 18


# ── Resize constants ─────────────────────────────────────────────────
_RESIZE_MARGIN = 8  # px from each edge; OS-level resize detection zone
_MIN_W = 860
_MIN_H = 600

logger = structlog.get_logger(__name__)


class MainWindow(QWidget):
    """
    Premium control surface for Rota AI.
    Thin orchestrator — page widgets own their own state.
    """

    def __init__(
        self,
        history_manager,
        on_start_clicked,
        on_stop_clicked,
        on_settings_clicked=None,
        snippets_manager=None,
        personal_dict=None,
        ai_processor=None,
        config=None,
        parent=None,
    ):
        super().__init__(parent)
        self.history_manager = history_manager
        self.on_start_clicked = on_start_clicked
        self.on_stop_clicked = on_stop_clicked
        self.on_settings_clicked = on_settings_clicked  # kept for tray/fallback
        self._settings_save_callback = None
        self._previous_page = "home"
        self.snippets_manager = snippets_manager
        self.personal_dict = personal_dict
        self.ai_processor = ai_processor
        self._config = config

        self._is_maximized = False
        self.state_value = "IDLE"
        self.latest_raw_text = ""
        self.latest_cleaned_text = ""
        self._last_error_message = ""
        self._latest_timings = {}
        self._latency_summary = ""
        self.nav_buttons: dict[str, QPushButton] = {}

        # ── Resize state ─────────────────────────────────────────────
        self.setMouseTracking(True)
        self._resize_direction: set[str] = set()  # e.g. {'left', 'top'}
        self._drag_pos: QPoint | None = None
        self._show_grip = False  # show resize grip on hover near bottom-right corner
        self._last_cursor_shape: Qt.CursorShape | None = None  # cache to avoid redundant setCursor

        self.setWindowTitle("Rota")
        self.resize(1060, 720)
        self.setMinimumSize(_MIN_W, _MIN_H)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._init_ui()
        self._apply_configured_font()
        self.home_page.refresh_history()
        self._select_page("home")

    # ══════════════════════════════════════════════════════════════
    # UI construction
    # ══════════════════════════════════════════════════════════════
    def _init_ui(self):
        from ui.styles.tokens import desktop_palette

        self.setPalette(desktop_palette(self.palette()))
        self.setStyleSheet(ROTA_QSS)

        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(
            _VISUAL_MARGIN, _VISUAL_MARGIN, _VISUAL_MARGIN, _VISUAL_MARGIN
        )

        self.container = QFrame()
        self.container.setObjectName("MainContainer")

        container_v = QHBoxLayout(self.container)
        container_v.setContentsMargins(0, 0, 0, 0)
        container_v.setSpacing(0)
        container_v.addWidget(self._build_sidebar())

        content = QVBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        content.addWidget(self._build_titlebar())

        self.content_stack = QStackedWidget()
        self.content_stack.setObjectName("Pages")
        self.home_page = HomePage(
            self.history_manager, self.ai_processor, self._config, parent=self
        )
        self.insights_page = InsightsPage(self._config, self.history_manager, parent=self)
        self.history_page = HistoryPage(self.history_manager, self.ai_processor, self._config, self)
        self.home_page.dictionary_requested.connect(lambda: self._select_page("dictionary"))
        self.home_page.settings_requested.connect(lambda: self._select_page("settings"))
        self.home_page.history_requested.connect(lambda: self._select_page("history"))
        self.home_page.start_requested.connect(self.on_start_clicked)
        self.home_page.stop_requested.connect(self.on_stop_clicked)
        self.history_page.changed.connect(self.home_page.refresh_history)
        self.history_page.changed.connect(self.insights_page.refresh_comparison)
        self.dictionary_page = DictionaryPage(self.personal_dict, parent=self)
        self.snippets_page = SnippetsPage(self.snippets_manager, parent=self)
        self.settings_page = SettingsPage(
            self._config,
            on_save=self._on_settings_saved,
            on_back=self._on_settings_back,
            parent=self,
        )

        self.help_page = HelpPage(self._config)
        self.page_indexes = {
            "help": self.content_stack.addWidget(self.help_page),
            "home": self.content_stack.addWidget(self.home_page),
            "history": self.content_stack.addWidget(self.history_page),
            "insights": self.content_stack.addWidget(self.insights_page),
            "dictionary": self.content_stack.addWidget(self.dictionary_page),
            "snippets": self.content_stack.addWidget(self.snippets_page),
            "settings": self.content_stack.addWidget(self.settings_page),
        }
        content.addWidget(self.content_stack, 1)
        container_v.addLayout(content, 1)

        self.root_layout.addWidget(self.container)
        self._navigation_shortcuts = []
        for index, key in enumerate(("home", "history", "dictionary", "snippets", "settings"), 1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.activated.connect(lambda k=key: self._select_page(k))
            self._navigation_shortcuts.append(shortcut)
        settings_shortcut = QShortcut(QKeySequence("Ctrl+,"), self)
        settings_shortcut.activated.connect(lambda: self._select_page("settings"))
        self._navigation_shortcuts.append(settings_shortcut)

    # ══════════════════════════════════════════════════════════════
    # Title Bar
    # ══════════════════════════════════════════════════════════════
    def _build_titlebar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("TitleBar")
        bar.setFixedHeight(48)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(22, 0, 8, 0)
        self.dot = QLabel("●")
        self.dot.setStyleSheet("color:#b8ad99")
        lay.addWidget(self.dot)
        self._status_pill = QLabel("Checking readiness…")
        self._status_pill.setObjectName("StatusPill")
        lay.addWidget(self._status_pill)
        lay.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("HubSearch")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(navigation_icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setPlaceholderText("Search…")
        self.search.setAccessibleName("Search dictations, dictionary or snippets")
        self.search.setFixedWidth(220)
        self.search.returnPressed.connect(self._search_history)
        self.search.textChanged.connect(self._filter_page)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.search.setFocus)
        lay.addWidget(self.search)
        lay.addSpacing(12)

        lay.setSpacing(4)
        for obj_name, callback in [
            ("WinBtn", self.showMinimized),
            ("MaxBtn", self._toggle_maximize),
            ("CloseBtn", self.hide),
        ]:
            btn = QPushButton()
            btn.setIcon(action_icon(obj_name))
            btn.setIconSize(QSize(20, 20))
            btn.setObjectName(obj_name)
            btn.setFixedSize(40, 32)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(callback)
            btn.setAccessibleName(
                {
                    "WinBtn": "Minimize Rota",
                    "MaxBtn": "Maximize Rota",
                    "CloseBtn": "Hide Rota to tray",
                }[obj_name]
            )
            btn.setToolTip(btn.accessibleName())
            lay.addWidget(btn)
            if obj_name == "MaxBtn":
                self._max_btn = btn

        return bar

    def _toggle_maximize(self):
        if self._is_maximized:
            self._is_maximized = False
            self.root_layout.setContentsMargins(
                _VISUAL_MARGIN, _VISUAL_MARGIN, _VISUAL_MARGIN, _VISUAL_MARGIN
            )
            self.container.setStyleSheet("")
            self.showNormal()
            # showNormal triggers resizeEvent → timer → _update_window_region re-applies clip
            self._max_btn.setIcon(action_icon("MaxBtn"))
            self._max_btn.setAccessibleName("Maximize Rota")
            self._max_btn.setToolTip("Maximize Rota")
        else:
            self._is_maximized = True
            # Remove the SetWindowRgn clip so window fills the screen edge-to-edge
            if sys.platform == "win32":
                try:
                    clear_window_region(int(self.winId()))
                except Exception:
                    pass
            self.root_layout.setContentsMargins(0, 0, 0, 0)
            self.container.setStyleSheet(
                f"QFrame#MainContainer {{ background-color: {CLR_BASE};"
                f" border-radius: 0px; border: none; }}"
            )
            self.showMaximized()
            self._max_btn.setIcon(action_icon("RestoreBtn"))
            self._max_btn.setAccessibleName("Restore Rota")
            self._max_btn.setToolTip("Restore Rota")

    # ══════════════════════════════════════════════════════════════
    # Sidebar
    # ══════════════════════════════════════════════════════════════
    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(SIDEBAR_W)
        lay = QVBoxLayout(sidebar)
        lay.setContentsMargins(10, 18, 10, 20)
        brand = QHBoxLayout()
        brand.setContentsMargins(14, 0, 0, 28)
        mark = QLabel()
        mark.setObjectName("RotaMark")
        mark.setPixmap(rota_mark())
        brand.addWidget(mark)
        title = QLabel("Rota")
        title.setObjectName("Wordmark")
        brand.addWidget(title, 1)
        lay.addLayout(brand)
        lay.setSpacing(4)
        for key, title in [
            ("home", "Home"),
            ("history", "History"),
            ("dictionary", "Dictionary"),
            ("snippets", "Snippets"),
            ("insights", "Insights"),
        ]:
            btn = QPushButton()
            btn.setText("   " + title)
            btn.setToolTip(title)
            btn.setIcon(navigation_icon(key))
            btn.setIconSize(QSize(20, 20))
            btn.setObjectName("NavBtn")
            btn.setCheckable(True)
            btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            btn.setAccessibleName(title)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, k=key: self._select_page(k))
            self.nav_buttons[key] = btn
            lay.addWidget(btn)

        lay.addStretch()

        settings_btn = QPushButton("   Settings")
        settings_btn.setToolTip("Settings")
        settings_btn.setIconSize(QSize(20, 20))
        settings_btn.setIcon(navigation_icon("settings"))
        settings_btn.setObjectName("SettingsNavBtn")
        settings_btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        settings_btn.setCheckable(True)
        settings_btn.setAccessibleName("Settings")
        settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        settings_btn.clicked.connect(lambda: self._select_page("settings"))
        lay.addWidget(settings_btn)
        self.nav_buttons["settings"] = settings_btn
        help_btn = QPushButton("   Help")
        help_btn.setCheckable(True)
        help_btn.setIcon(navigation_icon("help"))
        help_btn.setIconSize(QSize(20, 20))
        self.nav_buttons["help"] = help_btn
        help_btn.setToolTip("Help and shortcuts")
        help_btn.setAccessibleName("Help and shortcuts")
        help_btn.setObjectName("NavBtn")
        help_btn.clicked.connect(self._show_help)
        lay.addWidget(help_btn)

        return sidebar

    # ══════════════════════════════════════════════════════════════
    # Navigation
    # ══════════════════════════════════════════════════════════════
    def _select_page(self, key: str):
        if self.content_stack.currentIndex() != self.page_indexes[key]:
            self.search.clear()
        if key == "settings":
            # Remember where we came from so Back goes to the right page
            self._previous_page = self._previous_page or "home"
            self.settings_page._load_config()
        else:
            self._previous_page = key
        self.content_stack.setCurrentIndex(self.page_indexes[key])
        for k, btn in self.nav_buttons.items():
            btn.setChecked(k == key)
        if key == "dictionary":
            self.dictionary_page.refresh()
        elif key == "snippets":
            self.snippets_page.refresh()
        elif key == "insights":
            QTimer.singleShot(60, self._animate_insights_entry)
        elif key == "history":
            self.history_page.refresh()
        elif key == "home":
            self.home_page.refresh_config()
            self.home_page.refresh_history()

    def _show_help(self):
        self._select_page("help")

    def _filter_page(self, query):
        page = self.content_stack.currentWidget()
        if page is self.dictionary_page:
            page._dict_search_input.setText(query)
        elif page is self.snippets_page:
            page._search_box.setText(query)
        elif page is self.history_page:
            page.search.setText(query)

    def _search_history(self):
        if self.content_stack.currentWidget() in (self.dictionary_page, self.snippets_page):
            return
        query = self.search.text()
        self._select_page("history")
        self.search.setText(query)
        self._filter_page(query)

    def _animate_insights_entry(self):
        self.insights_page.animate_entry()

    # ══════════════════════════════════════════════════════════════
    # Settings page hooks
    # ══════════════════════════════════════════════════════════════

    def _on_settings_saved(self):
        """Called after settings are saved. Invokes the external save callback."""
        if self._settings_save_callback:
            self._settings_save_callback()
        self._select_page(self._previous_page)

    def _on_settings_back(self):
        """Called when the user clicks Back on the settings page — no save."""
        self._select_page(self._previous_page)

    def navigate_to_settings(self, save_callback=None):
        """Navigate to the settings page with an optional post-save callback.

        Called by rota_app (from tray or other triggers) to open settings
        inside the main window instead of a separate dialog.
        """
        self._settings_save_callback = save_callback
        self._select_page("settings")

    # ══════════════════════════════════════════════════════════════
    # Public API — called by controller.py
    # ══════════════════════════════════════════════════════════════
    def refresh_history(self, highlight_latest: bool = False):
        self.home_page.refresh_history(highlight_latest)
        if self.insights_page.isVisible():
            self.insights_page.refresh_comparison()
        if self.history_page.isVisible():
            self.history_page.refresh()

    def update_state(self, state: str, session_id=None):
        self.state_value = state
        states = {
            "IDLE": (
                "Ready" if getattr(self, "_recording_ready", False) else "Checking readiness…",
                CLR_ACCENT,
            ),
            "LISTENING": ("Listening · Esc to cancel", CLR_ACCENT),
            "PROCESSING": ("Processing · microphone off", CLR_WARNING),
            "SUCCESS": ("Done", CLR_ACCENT),
            "ERROR": ("Needs attention", CLR_ERROR),
        }
        text, color = states.get(state, ("Ready", CLR_ACCENT))
        self._status_pill.setText(text)
        self._status_pill.setStyleSheet(
            f"color: {color}; font-size: 13px; font-weight: 500; background: transparent;"
        )
        self.home_page.update_status(text, color)

    def update_metrics(self, words_or_dashboard, wpm=None, recording_seconds=None):
        if not hasattr(self, "insights_page"):
            return

        if isinstance(words_or_dashboard, dict):
            today = words_or_dashboard.get("today", {})
            lifetime = words_or_dashboard.get("lifetime", {})
            today_words = int(today.get("words", 0))
            today_wpm = int(today.get("wpm", 0))
            lifetime_words = int(lifetime.get("words", 0))
        else:
            today_words = int(words_or_dashboard or 0)
            today_wpm = int(wpm or 0)
            lifetime_words = int(words_or_dashboard or 0)

        self.insights_page.update_from_dashboard(words_or_dashboard, wpm)
        self.home_page.update_stats(today_wpm, today_words, lifetime_words)

    def update_insight(self, summary, suggestion, clarity, conciseness):
        self.insights_page.update_insight(summary, suggestion, clarity, conciseness)

    def update_text_results(self, raw, cleaned):
        self.latest_raw_text = raw or ""
        self.latest_cleaned_text = cleaned or ""

    def apply_font_settings(self):
        if not self._config:
            return
        fam = self._config.get("ui_font_family", "Segoe UI")
        sz = int(self._config.get("ui_font_size", 14))
        scope = self._config.get("ui_font_scope", "app")
        font = QFont(fam)
        font.setPixelSize(sz)
        patched_qss = ROTA_QSS.replace("'Segoe UI'", f"'{fam}'").replace(
            "font-size: 15px", f"font-size: {sz}px", 1
        )

        if scope == "app":
            QApplication.instance().setFont(font)
            self.setStyleSheet(patched_qss)
        elif scope == "main_window":
            self.setFont(font)
            self.setStyleSheet(patched_qss)
        elif scope == "history":
            self.home_page.set_history_font(font)
            self.history_page.set_history_font(font)
        # overlay manages its own font — no action needed

        # Force re-apply font on the settings page itself
        if hasattr(self, "settings_page") and self.settings_page.isVisible():
            self.settings_page._update_font_preview()

    # Stub methods — satisfy controller interface without logic
    def update_timings(self, timings):
        self._latest_timings = timings

    def update_latency_summary(self, summary: str) -> None:
        """Store rolling latency summary. Displayed in the debug window."""
        self._latency_summary = summary

    def update_memory(self, buffer_mb: float, total_mb: float) -> None:
        pass

    def show_unsaved_transcript(self, text):
        self.home_page._latest = text
        self.home_page.recent_text.setText(text[:320])
        self.home_page.copy_button.show()
        self.home_page.set_notice(
            "Could not save this transcript. Copy the latest words before closing Rota."
        )

    def update_hotkey_status(self, msg):
        self._hotkey_status = msg
        ready = "ready" in msg.lower() and not any(
            word in msg.lower() for word in ("loading", "unavailable", "failed", "not ready")
        )
        self.dot.setStyleSheet("color:#95ce63" if ready else "color:#f8c979")
        self._recording_ready = ready
        if self.state_value == "IDLE":
            self._status_pill.setText("Ready" if ready else "Setup needed")
            self.home_page.update_status(
                "Ready to dictate" if ready else msg, CLR_ACCENT if ready else CLR_WARNING
            )
        self.home_page.set_notice("" if ready else msg)
        self.home_page.refresh_config()

    def update_health_status(self, status, issues):
        self._health_status = status
        if issues:
            self.home_page.set_notice("\n".join(str(issue) for issue in issues))

    def set_error_details(self, msg):
        self._last_error_message = msg
        self.home_page.set_notice(msg)

    def set_recording_enabled(self, enabled, reason=""):
        self._recording_ready = enabled
        self.home_page.set_recording_enabled(enabled, reason)

    # ══════════════════════════════════════════════════════════════
    # Window events
    # ══════════════════════════════════════════════════════════════

    @staticmethod
    def _edge_cursor(dirs: frozenset[str]) -> Qt.CursorShape:
        """Return the cursor shape for a given set of edge directions."""
        if not dirs:
            return Qt.CursorShape.ArrowCursor
        if dirs == frozenset({"left"}) or dirs == frozenset({"right"}):
            return Qt.CursorShape.SizeHorCursor
        if dirs == frozenset({"top"}) or dirs == frozenset({"bottom"}):
            return Qt.CursorShape.SizeVerCursor
        if dirs in (frozenset({"top", "left"}), frozenset({"bottom", "right"})):
            return Qt.CursorShape.SizeFDiagCursor
        if dirs in (frozenset({"top", "right"}), frozenset({"bottom", "left"})):
            return Qt.CursorShape.SizeBDiagCursor
        return Qt.CursorShape.ArrowCursor

    def _detect_edges(self, local_pos) -> set[str]:
        """Detect which edges of the window the cursor is hovering near."""
        x, y = local_pos.x(), local_pos.y()
        w, h = self.width(), self.height()
        m = _RESIZE_MARGIN
        dirs: set[str] = set()
        if x <= m:
            dirs.add("left")
        if x >= w - m:
            dirs.add("right")
        if y <= m:
            dirs.add("top")
        if y >= h - m:
            dirs.add("bottom")
        return dirs

    def showEvent(self, event):
        super().showEvent(event)
        if self.history_page.isVisible():
            self.history_page.refresh()
        # Defer window effects so the native HWND is fully mapped
        QTimer.singleShot(0, self._apply_window_effects)

    def resizeEvent(self, event):
        """Recalculate the window's rounded-corner clip region on resize."""
        super().resizeEvent(event)
        if not self._is_maximized:
            QTimer.singleShot(0, self._update_window_region)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint()
            self._resize_direction = self._detect_edges(event.position())

    def mouseMoveEvent(self, event):
        if self._is_maximized:
            return

        pos = event.position()
        buttons = event.buttons()

        # ── Hover (no button) → update cursor shape + grip visibility ──
        if buttons == Qt.MouseButton.NoButton:
            dirs = self._detect_edges(pos)
            new_cursor = self._edge_cursor(frozenset(dirs))
            # Only update cursor when the shape changes — prevents overriding
            # child widget cursors (buttons, text fields, etc.)
            if new_cursor != self._last_cursor_shape:
                self._last_cursor_shape = new_cursor
                if new_cursor == Qt.CursorShape.ArrowCursor:
                    self.unsetCursor()  # Let Qt manage child widget cursors naturally
                else:
                    self.setCursor(new_cursor)
            # Show resize grip when hovering near bottom-right corner
            show_grip = "bottom" in dirs and "right" in dirs
            if show_grip != self._show_grip:
                self._show_grip = show_grip
                self.update()
            return

        # ── Drag (left button) → resize or move ──
        if buttons & Qt.MouseButton.LeftButton and self._drag_pos is not None:
            delta = event.globalPosition().toPoint() - self._drag_pos
            self._drag_pos = event.globalPosition().toPoint()

            if self._resize_direction:
                self._do_resize(delta)
            elif pos.y() < 50:
                # Only drag when cursor is in title-bar vicinity
                self.move(self.x() + delta.x(), self.y() + delta.y())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._resize_direction = set()
            self._drag_pos = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 42:
            self._toggle_maximize()

    def _do_resize(self, delta):
        """Apply a pixel delta to the window geometry based on active edges."""
        x, y, w, h = self.x(), self.y(), self.width(), self.height()
        dx, dy = delta.x(), delta.y()

        # Clamp each edge independently, recording how much was actually used
        if "left" in self._resize_direction:
            new_w = w - dx
            if new_w >= _MIN_W:
                x += dx
                w = new_w
        elif "right" in self._resize_direction:
            new_w = w + dx
            if new_w >= _MIN_W:
                w = new_w

        if "top" in self._resize_direction:
            new_h = h - dy
            if new_h >= _MIN_H:
                y += dy
                h = new_h
        elif "bottom" in self._resize_direction:
            new_h = h + dy
            if new_h >= _MIN_H:
                h = new_h

        self.setGeometry(x, y, w, h)

    # ══════════════════════════════════════════════════════════════
    # Window effects (blur + rounded corners via OS clip region)
    # ══════════════════════════════════════════════════════════════

    def _apply_window_effects(self) -> None:
        """Apply OS-level rounded corners, DWM transparency, and acrylic blur.

        Uses THREE approaches for maximum reliability:
        1. DwmSetWindowAttribute (Win11 native) — tells DWM to round corners
           at the compositor level, hardware-accelerated.
        2. SetWindowRgn (Win10/11) — physically clips the OS window HWND so
           corners are genuinely transparent wherever the cursor goes.
        3. DWM glass + acrylic blur for the visual depth effect.
        """
        if sys.platform != "win32":
            return
        try:
            win_id = int(self.winId())
            # 1. Windows 11 native corner rounding (no-op on Win10)
            apply_win11_rounded_corners(win_id)
            # 2. DWM glass extends into client area — prevents white rect artifact
            apply_dwm_transparency(win_id)
            # 3. Acrylic blur effect
            apply_blur(win_id)
            # 4. Physical OS-level clip to rounded rect (works on Win10 + Win11)
            self._update_window_region()
        except Exception:
            logger.warning("window_effects_failed", exc_info=True)

    def _update_window_region(self) -> None:
        """Re-apply the rounded-rect clip region at the OS level.

        Uses ``SetWindowRgn`` (via ``set_pill_window_region``) which operates
        in **physical (device) pixels**. We multiply by DPR for correct clipping
        on high-DPI displays.

        Called on show, resize, and restore-from-maximized.
        """
        if sys.platform != "win32":
            return
        try:
            dpr = self.devicePixelRatio() or 1.0
            w = int(self.width() * dpr)
            h = int(self.height() * dpr)
            if w > 0 and h > 0:
                set_pill_window_region(
                    int(self.winId()),
                    w,
                    h,
                    _ROUNDED_RADIUS,
                )
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════
    # Paint — resize grip + container border
    # ══════════════════════════════════════════════════════════════

    def paintEvent(self, event):
        """Draw a subtle resize grip at the container's bottom-right corner."""
        super().paintEvent(event)
        if self._is_maximized or not self._show_grip:
            return
        # Grip sits at the container's bottom-right corner
        cx = self.container.width() - 2  # 2px inset from container right edge
        cy = self.container.height() - 2  # 2px inset from container bottom edge
        ox = self.container.x()  # translate from MainWindow coords
        oy = self.container.y()
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(255, 255, 255, 80), 1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            # Three short diagonal lines — classic Windows resize grip
            for i in range(3):
                off = i * 5
                painter.drawLine(
                    ox + cx - off,
                    oy + cy - 8,
                    ox + cx - 8,
                    oy + cy - off,
                )
        finally:
            painter.end()

    def _apply_configured_font(self):
        self.apply_font_settings()
