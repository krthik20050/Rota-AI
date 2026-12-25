"""
Rota AI — Snippets Page (rebuilt)
=================================
Native two-panel manager: a filterable card list on the left and a
single focused editor on the right.

Design rules kept from the codebase:
- PySide6 widgets, page-local QSS keyed on objectName
- Shared warm neutral tokens, matching the desktop shell
- No full-list rebuilds on small state changes: toggles and renames update
  the affected row in place; the list rebuilds only when the *set* of visible
  rows changes (filter change, add, delete)
- Every selectable surface is a real button with hover/pressed states
"""

from __future__ import annotations

import datetime
import re

import structlog
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.styles.tokens import COLORS

logger = structlog.get_logger(__name__)

ACCENT = COLORS["accent"]
ACCENT_DIM = COLORS["surface_active"]
ACCENT_LINE = COLORS["border_strong"]
SURFACE = COLORS["surface"]
SURFACE_ALT = COLORS["surface_hover"]
BORDER = COLORS["border"]
TEXT_PRIMARY = COLORS["text_primary"]
TEXT_SECONDARY = COLORS["text_secondary"]
TEXT_MUTED = COLORS["text_tertiary"]
DANGER = COLORS["error"]
WARNING = COLORS["warning"]

MAX_TRIGGER = 60
MAX_EXPANSION = 4000

VARIABLES = (
    "date",
    "time",
    "today",
    "day",
    "month",
    "year",
    "datetime",
    "timestamp",
    "clipboard",
    "cursor",
)

_PAGE_QSS = f"""
QFrame#SnpCard {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#SnpCard:hover {{
    border: 1px solid {COLORS["surface_active"]};
    background: {SURFACE_ALT};
}}
QFrame#SnpCardSelected {{
    background: {ACCENT_DIM};
    border: 1px solid {ACCENT_LINE};
    border-radius: 10px;
}}
QFrame#SnpEditorCard {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QLabel#PageTitle {{
    color: {TEXT_PRIMARY};
    font-size: 28px;
    font-weight: 600;
    background: transparent;
}}
QLabel#Subtitle {{
    color: {TEXT_MUTED};
    font-size: 14px;
    background: transparent;
}}
QLabel#SectionTitle {{
    color: {TEXT_SECONDARY};
    font-size: 14px;
    font-weight: 600;
    background: transparent;
}}
QLabel#CardTrigger {{
    color: {TEXT_PRIMARY};
    font-size: 13px;
    font-weight: 600;
    background: transparent;
}}
QLabel#CardPreview {{
    color: {TEXT_MUTED};
    font-size: 14px;
    background: transparent;
}}
QLabel#CardDisabled {{ color: {TEXT_MUTED}; }}
QPushButton#Chip {{
    background: {COLORS["surface_secondary"]};
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER};
    border-radius: 12px;
    padding: 4px 12px;
    font-size: 14px;
}}
QPushButton#Chip:hover {{ background: {COLORS["surface_secondary"]}; }}
QPushButton#ChipOn {{
    background: {ACCENT_DIM};
    color: {ACCENT};
    border: 1px solid {ACCENT_LINE};
    border-radius: 12px;
    padding: 4px 12px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#ChipOn:hover {{ background: {COLORS["surface_active"]}; }}
QLineEdit#SnpSearch {{
    background: {COLORS["surface_secondary"]};
    border: 1px solid {BORDER};
    border-radius: 8px;
    color: {TEXT_PRIMARY};
    padding: 6px 10px;
    font-size: 14px;
}}
QLineEdit#SnpSearch:focus {{ border: 1px solid {COLORS["surface_active"]}; }}
QLineEdit#SnpField {{
    background: {COLORS["surface_secondary"]};
    border: 1px solid {BORDER};
    border-radius: 8px;
    color: {TEXT_PRIMARY};
    padding: 8px 10px;
    font-size: 13px;
}}
QLineEdit#SnpField:focus {{ border: 1px solid {COLORS["surface_active"]}; }}
QTextEdit#SnpExpansion {{
    background: {COLORS["surface_secondary"]};
    border: 1px solid {BORDER};
    border-radius: 8px;
    color: {TEXT_PRIMARY};
    padding: 8px 10px;
    font-size: 14px;
    selection-background-color: {COLORS["surface_active"]};
}}
QTextEdit#SnpExpansion:focus {{ border: 1px solid {COLORS["surface_active"]}; }}
QLabel#PreviewBox {{
    background: {COLORS["surface_secondary"]};
    border: 1px solid {BORDER};
    border-radius: 8px;
    color: {TEXT_SECONDARY};
    font-size: 14px;
}}
QPushButton#Primary {{
    background: {ACCENT};
    color: {COLORS["surface"]};
    border: none;
    border-radius: 11px;
    padding: 6px 16px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#Primary:hover {{ background: {COLORS["accent_hover"]}; }}
QPushButton#Primary:disabled {{
    background: {COLORS["surface_active"]};
    color: {COLORS["text_tertiary"]};
}}
QPushButton#Ghost {{
    background: {COLORS["surface_secondary"]};
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER};
    border-radius: 11px;
    padding: 6px 12px;
    font-size: 14px;
}}
QPushButton#Ghost:hover {{ background: {COLORS["surface_secondary"]}; color: {TEXT_PRIMARY}; }}
QPushButton#DangerGhost {{
    background: transparent;
    color: {DANGER};
    border: 1px solid {COLORS["error"]};
    border-radius: 11px;
    padding: 6px 12px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#DangerGhost:hover {{ background: #AC2439; color: #FFFFFF; }}
QPushButton#VarBtn {{
    background: {COLORS["surface_secondary"]};
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 14px;
    font-family: Consolas, monospace;
}}
QPushButton#VarBtn:hover {{
    background: {ACCENT_DIM};
    color: {ACCENT};
    border: 1px solid {ACCENT_LINE};
}}
QPushButton#Toggle {{
    border: none;
    border-radius: 9px;
    color: {COLORS["surface"]};
    font-size: 14px;
    font-weight: 800;
    background: {COLORS["surface_secondary"]};
    color: {TEXT_MUTED};
}}
QPushButton#ToggleOn {{ background: {ACCENT}; color: {COLORS["surface"]}; }}
QLabel#Badge {{
    background: {COLORS["surface_secondary"]};
    color: {TEXT_MUTED};
    border-radius: 6px;
    padding: 1px 6px;
    font-size: 14px;
    font-weight: 600;
}}
QLabel#EmptyIcon {{ font-size: 34px; background: transparent; }}
QLabel#EmptyTitle {{ color: {TEXT_SECONDARY}; font-size: 14px; font-weight: 600; background: transparent; }}
QLabel#EmptySub {{ color: {TEXT_MUTED}; font-size: 14px; background: transparent; }}
"""


def _resolve_preview(text: str) -> str:
    """Resolve the variables a preview can show without side effects."""
    now = datetime.datetime.now()
    out = text
    out = out.replace("{{date}}", now.strftime("%Y-%m-%d"))
    out = out.replace("{{time}}", now.strftime("%H:%M:%S"))
    out = out.replace("{{today}}", now.strftime("%A, %B %d, %Y"))
    out = out.replace("{{day}}", now.strftime("%d"))
    out = out.replace("{{month}}", now.strftime("%m"))
    out = out.replace("{{year}}", now.strftime("%Y"))
    out = out.replace("{{datetime}}", now.strftime("%Y-%m-%d %H:%M"))
    out = out.replace("{{timestamp}}", str(int(now.timestamp())))
    out = out.replace("{{clipboard}}", "[clipboard content]")
    out = out.replace("{{cursor}}", "|")
    return out


_PAGE_QSS += """
QFrame#SnpCard,QFrame#SnpCardSelected {background:transparent;border:none;border-bottom:1px solid #655f51;border-radius:0;}
QFrame#SnpCard:hover,QFrame#SnpCard:focus {background:#302f27;}
QLabel#CardPreview,QLabel#CardTrigger {font-size:15px;color:#f8eddb;font-weight:400;}
QPushButton#Primary {background:#f8eacf;color:#191a17;}
"""


class _SnippetCard(QFrame):
    """One snippet row in the list. Click = select; pill = toggle in place."""

    clicked = Signal(str)
    toggled = Signal(str)

    def __init__(self, trigger: str, expansion: str, enabled: bool, parent=None):
        super().__init__(parent)
        self.trigger = trigger
        self.expansion = expansion
        self.enabled = enabled
        self.setObjectName("SnpCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"Edit snippet {trigger}")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        h = QHBoxLayout(self)
        h.setContentsMargins(12, 9, 10, 9)
        h.setSpacing(10)

        txt = QHBoxLayout()
        txt.setSpacing(14)
        self._trig_lbl = QLabel(trigger or "Untitled snippet")
        self._trig_lbl.setObjectName("CardTrigger")
        self._trig_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._trig_lbl.setToolTip(trigger)
        preview = expansion.replace("\n", " ").strip()
        if len(preview) > 60:
            preview = preview[:58] + "…"
        self._prev_lbl = QLabel(preview or "empty expansion")
        self._prev_lbl.setObjectName("CardPreview")
        self._prev_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._prev_lbl.setToolTip(expansion)
        txt.addWidget(self._trig_lbl, 1)
        txt.addWidget(self._prev_lbl, 3)
        h.addLayout(txt, 1)

        n_vars = len(re.findall(r"\{\{([^}]+)\}\}", expansion))
        if n_vars:
            badge = QLabel(f"{n_vars} var" + ("s" if n_vars > 1 else ""))
            badge.setObjectName("Badge")
            h.addWidget(badge)

        self._pill = QPushButton("ON" if enabled else "OFF")
        self._pill.setObjectName("ToggleOn" if enabled else "Toggle")
        self._pill.setMinimumSize(42, 30)
        self._pill.setAccessibleName(f"Enable or disable snippet {trigger}")
        self._pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pill.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._pill.clicked.connect(lambda: self.toggled.emit(self.trigger))
        h.addWidget(self._pill)
        edit = QPushButton("✎")
        edit.setObjectName("Plain")
        edit.setAccessibleName("Edit " + trigger)
        edit.clicked.connect(lambda: self.clicked.emit(self.trigger))
        h.addWidget(edit)

    def set_selected(self, selected: bool) -> None:
        self.setObjectName("SnpCardSelected" if selected else "SnpCard")
        self.setStyleSheet(_PAGE_QSS)

    def set_enabled_state(self, enabled: bool) -> None:
        self.enabled = enabled
        self._pill.setText("ON" if enabled else "OFF")
        self._pill.setObjectName("ToggleOn" if enabled else "Toggle")
        self.setStyleSheet(_PAGE_QSS)
        self._trig_lbl.setStyleSheet(
            "" if enabled else f"color: {TEXT_MUTED}; text-decoration: line-through;"
        )

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.trigger)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.trigger)
            event.accept()
            return
        super().keyPressEvent(event)


class SnippetsPage(QWidget):
    """Native snippet manager: list and focused editor."""

    def __init__(self, snippets_manager, parent=None):
        super().__init__(parent)
        self.snippets_manager = snippets_manager
        self._selected: str | None = None
        self._creating_new = False
        self._search = ""
        self._category = "__all__"
        self._dirty = False
        self._cards: dict[str, _SnippetCard] = {}
        self.setStyleSheet(_PAGE_QSS)
        self._build_ui()
        self._reload_list()
        self._load_editor(None)

    # ── UI construction ───────────────────────────────────────────────────

    def _build_ui(self) -> None:
        page = QVBoxLayout(self)
        from ui.components.landscape import Landscape

        page.setContentsMargins(16, 14, 16, 20)
        page.setSpacing(12)
        page.addWidget(Landscape("Snippets", "Say a short phrase to insert longer text"))
        header = QHBoxLayout()
        page.addLayout(header)
        lay = QVBoxLayout()
        page.addLayout(lay, 1)
        lay.setSpacing(20)

        # ── Left: header, search, chips, card list ───────────────────────
        self.library = QWidget()
        left = QVBoxLayout(self.library)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(10)

        title = QLabel("Personal snippets")
        title.setObjectName("SectionHeading")
        header.addWidget(title, 1)

        self._search_box = QLineEdit()
        self._search_box.setObjectName("SnpSearch")
        self._search_box.setPlaceholderText("Search triggers and content…")
        self._search_box.setFixedHeight(36)
        self._search_box.setClearButtonEnabled(True)
        self._search_box.textChanged.connect(self._on_search)
        self._search_box.setParent(self)
        self._search_box.hide()

        self._chip_row = QHBoxLayout()
        self._chip_row.setSpacing(6)
        left.addLayout(self._chip_row)

        self._list_scroll = QScrollArea()
        self._list_scroll.setWidgetResizable(True)
        self._list_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list_container = QWidget()
        self._list_container.setStyleSheet("background: transparent;")
        self._list_layout = QVBoxLayout(self._list_container)
        self._list_layout.setContentsMargins(0, 2, 4, 2)
        self._list_layout.setSpacing(6)
        self._list_scroll.setWidget(self._list_container)
        labels = QHBoxLayout()
        labels.setContentsMargins(12, 0, 100, 0)
        labels.addWidget(QLabel("When I say"), 1)
        labels.addWidget(QLabel("Insert this text"), 3)
        left.addLayout(labels)
        left.addWidget(self._list_scroll, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        add_btn = QPushButton("New snippet")
        add_btn.setObjectName("Primary")
        add_btn.setFixedHeight(36)
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self._on_new)

        for label, slot in (
            ("Import", self._on_import),
            ("Export", self._on_export),
        ):
            b = QPushButton(label)
            b.setObjectName("Ghost")
            b.setFixedHeight(36)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(slot)
            btn_row.addWidget(b)
        btn_row.addWidget(add_btn)
        header.addLayout(btn_row)

        lay.addWidget(self.library)

        # ── Right: editor / empty state ──────────────────────────────────
        self._editor_stack = QVBoxLayout()
        self._editor_stack.setSpacing(0)
        lay.addLayout(self._editor_stack)

        self._editor = self._build_editor()
        self._empty = QScrollArea()
        self._empty.setWidgetResizable(True)
        self._empty.setWidget(self._build_empty_state())
        self._editor_stack.addWidget(self._empty)
        self.editor_scroll = QScrollArea()
        self.editor_scroll.setWidgetResizable(True)
        self.editor_scroll.setWidget(self._editor)
        self._editor_stack.addWidget(self.editor_scroll)
        self.close_editor = QPushButton("Back to snippets")
        self.close_editor.clicked.connect(self._close_editor)
        header.insertWidget(0, self.close_editor)

    def _close_editor(self):
        if not self._dirty or self._confirm_discard():
            self._selected = None
            self._load_editor(None)
            self._reload_list()

    def _build_empty_state(self) -> QWidget:
        from ui.components.hub import label, section

        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(20)
        layout.addWidget(label("Spoken shortcuts", "Editorial"))
        layout.addWidget(label("Choose New snippet to create a shortcut like the examples below"))
        examples, body = section()
        body.setSpacing(24)
        for i, (trigger, expansion) in enumerate(
            (
                ("When you say", "Rota inserts"),
                ("My sign off", "Thanks for your time,"),
                ("Meeting request", "Could we find a time to talk this week?"),
                ("Quick reply", "I’ll check and get back to you this afternoon."),
            )
        ):
            row = QHBoxLayout()
            row.setSpacing(20)
            row.addWidget(label(trigger, "SectionHeading" if i else "Subtitle"), 2)
            row.addWidget(label(expansion, "BannerBody" if i else "Subtitle"), 3)
            body.addLayout(row)
            if i < 3:
                line = QFrame()
                line.setObjectName("Rule")
                body.addWidget(line)
        layout.addWidget(examples)
        layout.addStretch()
        return w

    def _build_editor(self) -> QWidget:
        w = QWidget()
        outer = QVBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("SnpEditorCard")
        v = QVBoxLayout(card)
        v.setContentsMargins(22, 20, 22, 20)
        v.setSpacing(12)

        # Header row: title + delete
        head = QHBoxLayout()
        self._editor_title = QLabel("Edit snippet")
        self._editor_title.setObjectName("SectionTitle")
        head.addWidget(self._editor_title, 1)
        self._delete_btn = QPushButton("Delete")
        self._delete_btn.setObjectName("DangerGhost")
        self._delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._delete_btn.clicked.connect(self._on_delete)
        self._delete_btn.setVisible(False)
        head.addWidget(self._delete_btn)
        v.addLayout(head)

        # Trigger
        lbl = QLabel("SPOKEN TRIGGER")
        lbl.setObjectName("SectionTitle")
        v.addWidget(lbl)
        self._trigger_input = QLineEdit()
        self._trigger_input.setObjectName("SnpField")
        self._trigger_input.setAccessibleName("Spoken trigger")
        self._trigger_input.setPlaceholderText("e.g. email signature")
        self._trigger_input.textChanged.connect(self._on_dirty)
        v.addWidget(self._trigger_input)

        # Category
        cat_lbl = QLabel("CATEGORY")
        cat_lbl.setObjectName("SectionTitle")
        v.addWidget(cat_lbl)
        self._category_input = QLineEdit()
        self._category_input.setObjectName("SnpField")
        self._category_input.setAccessibleName("Snippet category")
        self._category_input.setPlaceholderText("Use Corrections for exact word replacements")
        self._category_input.setToolTip(
            "In Corrections, a whole word or phrase is replaced once, without fuzzy matching."
        )
        self._category_input.textChanged.connect(self._on_dirty)
        v.addWidget(self._category_input)

        # Expansion + counter
        exp_head = QHBoxLayout()
        exp_lbl = QLabel("EXPANSION TEXT")
        exp_lbl.setObjectName("SectionTitle")
        exp_head.addWidget(exp_lbl, 1)
        self._counter = QLabel("0 / 4000")
        self._counter.setObjectName("Subtitle")
        exp_head.addWidget(self._counter)
        v.addLayout(exp_head)

        self._expansion_input = QTextEdit()
        self._expansion_input.setObjectName("SnpExpansion")
        self._expansion_input.setAccessibleName("Expansion text")
        self._expansion_input.setPlaceholderText(
            "The full text Rota types when it hears the trigger…"
        )
        self._expansion_input.setMinimumHeight(150)
        self._expansion_input.textChanged.connect(self._on_expansion_changed)
        v.addWidget(self._expansion_input, 2)

        # Variable chips
        vars_lbl = QLabel("INSERT VARIABLE")
        vars_lbl.setObjectName("SectionTitle")
        v.addWidget(vars_lbl)
        var_row = QHBoxLayout()
        var_row.setSpacing(6)
        for var in VARIABLES:
            b = QPushButton(f"{{{{{var}}}}}")
            b.setObjectName("VarBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            b.clicked.connect(lambda _, v_=var: self._insert_var(v_))
            var_row.addWidget(b)
        var_row.addStretch()
        v.addLayout(var_row)

        # Live preview
        pv_lbl = QLabel("LIVE PREVIEW")
        pv_lbl.setObjectName("SectionTitle")
        v.addWidget(pv_lbl)
        self._preview = QLabel("Type an expansion to see how it will be typed…")
        self._preview.setObjectName("PreviewBox")
        self._preview.setWordWrap(True)
        self._preview.setMinimumHeight(52)
        self._preview.setAlignment(Qt.AlignmentFlag.AlignTop)
        v.addWidget(self._preview, 1)

        # Footer: hint + save
        foot = QHBoxLayout()
        self._dirty_lbl = QLabel("")
        self._dirty_lbl.setObjectName("Subtitle")
        foot.addWidget(self._dirty_lbl, 1)
        self._cancel_btn = QPushButton("Cancel")
        self._cancel_btn.setObjectName("Ghost")
        self._cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_btn.clicked.connect(self._on_cancel)
        self._cancel_btn.setVisible(False)
        foot.addWidget(self._cancel_btn)
        self._save_btn = QPushButton("Save  ·  Ctrl+S")
        self._save_btn.setObjectName("Primary")
        self._save_btn.setFixedHeight(36)
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.setEnabled(False)
        self._save_btn.clicked.connect(self._on_save)
        foot.addWidget(self._save_btn)
        v.addLayout(foot)

        outer.addWidget(card)
        save_sc = QShortcut(QKeySequence("Ctrl+S"), self)
        save_sc.activated.connect(self._on_save)
        esc_sc = QShortcut(QKeySequence("Escape"), self)
        esc_sc.activated.connect(self._on_cancel)
        return w

    # ── List rendering ────────────────────────────────────────────────────

    def _all_entries(self) -> dict[str, tuple[str, bool]]:
        if self.snippets_manager is None:
            return {}
        return self.snippets_manager.all_with_status()

    def _visible_entries(self) -> dict[str, tuple[str, bool, str]]:
        """Returns {trigger: (expansion, enabled, category)} after filtering."""
        data = self._all_entries()
        out: dict[str, tuple[str, bool, str]] = {}
        for trig, (exp, enabled) in data.items():
            cat = (
                self.snippets_manager.get_category(trig) if self.snippets_manager else ""
            ) or "Uncategorized"
            if self._category == "__starred__" and trig not in self._favorites():
                continue
            if self._category not in ("__all__", "__starred__") and cat != self._category:
                continue
            if self._search:
                q = self._search.lower()
                if q not in trig.lower() and q not in exp.lower() and q not in cat.lower():
                    continue
            out[trig] = (exp, enabled, cat)
        return out

    def _favorites(self) -> set[str]:
        cfg = getattr(self.snippets_manager, "_favorites", None)
        return set(cfg) if isinstance(cfg, set | list) else set()

    def _reload_chips(self) -> None:
        while self._chip_row.count():
            item = self._chip_row.takeAt(0)
            wdg = item.widget()
            if wdg:
                wdg.hide()
                wdg.deleteLater()
        # Buckets from the manager itself, so an empty "Uncategorized" group
        # never renders a dead chip.
        cats = ["__all__"]
        if self.snippets_manager:
            grouped = self.snippets_manager.all_categorized()
            cats += sorted(c for c in grouped if grouped[c])
        if len(cats) <= 2 and self._category == "__all__":
            return
        for cat in cats:
            label = "All" if cat == "__all__" else cat
            chip = QPushButton(label)
            chip.setObjectName("ChipOn" if cat == self._category else "Chip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            chip.clicked.connect(lambda _, c=cat: self._on_category(c))
            self._chip_row.addWidget(chip)
        self._chip_row.addStretch()

    def _reload_list(self) -> None:
        """Full rebuild — only called when the visible row set changes."""
        self._reload_chips()
        self._cards.clear()
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            wdg = item.widget()
            if wdg:
                wdg.hide()
                wdg.deleteLater()

        entries = self._visible_entries()
        if not entries:
            empty = QLabel(
                "No snippets match."
                if (self._search or self._category != "__all__")
                else "Your saved phrases will appear here."
            )
            empty.setObjectName("EmptySub")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._list_layout.addWidget(empty)
            self._list_layout.addStretch()
            return

        for trig, (exp, enabled, _cat) in reversed(list(entries.items())):
            card = _SnippetCard(trig, exp, enabled)
            card.clicked.connect(self._on_select)
            card.toggled.connect(self._on_toggle)
            card.set_selected(trig == self._selected)
            self._cards[trig] = card
            self._list_layout.addWidget(card)
        self._list_layout.addStretch()

    # ── In-place updates (no rebuild) ─────────────────────────────────────

    def _on_toggle(self, trig: str) -> None:
        if not self.snippets_manager:
            return
        self.snippets_manager.toggle(trig)
        enabled = self.snippets_manager.is_enabled(trig)
        card = self._cards.get(trig)
        if card:
            card.set_enabled_state(enabled)

    def _on_select(self, trig: str) -> None:
        if self._dirty and not self._confirm_discard():
            return
        self._selected = trig
        self._creating_new = False
        for t, card in self._cards.items():
            card.set_selected(t == trig)
        self._load_editor(trig)

    # ── Editor logic ──────────────────────────────────────────────────────

    def _load_editor(self, trig: str | None) -> None:
        # Programmatic population fires textChanged/textEdited signals; the
        # loading guard stops that from marking a freshly-loaded snippet as
        # dirty (Save would otherwise enable itself with no user edit).
        self._loading = True
        try:
            self._load_editor_inner(trig)
        finally:
            self._loading = False

    def _load_editor_inner(self, trig: str | None) -> None:
        self._dirty = False
        self._dirty_lbl.setText("")
        self._save_btn.setEnabled(False)
        self._cancel_btn.setVisible(False)
        entry = self._all_entries().get(trig) if trig else None
        self._creating_new = entry is None and trig is not None
        self.library.setVisible(bool(self._all_entries()) and trig is None)
        self.editor_scroll.setVisible(trig is not None)
        self.close_editor.setVisible(trig is not None)

        if entry is None:
            if trig is None:
                self._editor.setVisible(False)
                self._empty.setVisible(not self._all_entries())
                return
            # New snippet
            self._editor_title.setText("New snippet")
            self._trigger_input.clear()
            self._category_input.clear()
            self._expansion_input.clear()
            self._delete_btn.setVisible(False)
        else:
            self._editor_title.setText("Edit snippet")
            self._trigger_input.setText(trig)
            cat = (self.snippets_manager.get_category(trig) if self.snippets_manager else "") or ""
            self._category_input.setText(cat)
            self._expansion_input.setPlainText(entry[0])
            self._delete_btn.setVisible(True)

        self._empty.setVisible(False)
        self._editor.setVisible(True)
        self._trigger_input.setFocus()

    def _on_expansion_changed(self) -> None:
        text = self._expansion_input.toPlainText()
        n = len(text)
        self._counter.setText(f"{n} / {MAX_EXPANSION}")
        color = TEXT_MUTED
        if n > MAX_EXPANSION * 0.95:
            color = DANGER
        elif n > MAX_EXPANSION * 0.8:
            color = WARNING
        self._counter.setStyleSheet(f"color: {color}; font-size: 14px; background: transparent;")
        preview_src = text.strip()
        self._preview.setText(
            _resolve_preview(preview_src)
            if preview_src
            else "Type an expansion to see how it will be typed…"
        )
        self._on_dirty()

    def _on_dirty(self) -> None:
        if getattr(self, "_loading", False) or not self._editor.isVisible():
            return
        self._dirty = True
        self._dirty_lbl.setText("Unsaved changes")
        self._save_btn.setEnabled(bool(self._trigger_input.text().strip()))
        self._cancel_btn.setVisible(True)

    def _insert_var(self, var: str) -> None:
        self._expansion_input.insertPlainText(f"{{{{{var}}}}}")
        self._expansion_input.setFocus()

    def _on_save(self) -> None:
        if not self.snippets_manager or not self._editor.isVisible():
            return
        trigger = self._trigger_input.text().strip()
        expansion = self._expansion_input.toPlainText().strip()
        category = self._category_input.text().strip()
        if not trigger:
            self._dirty_lbl.setText("Trigger phrase is required")
            return
        if len(trigger) > MAX_TRIGGER:
            self._dirty_lbl.setText(f"Trigger too long (max {MAX_TRIGGER} chars)")
            return
        if len(expansion) > MAX_EXPANSION:
            self._dirty_lbl.setText(f"Expansion too long (max {MAX_EXPANSION} chars)")
            return

        original = None if self._creating_new else self._selected
        if original and original != trigger:
            self.snippets_manager.delete(original)
        ok, msg = self.snippets_manager.set(trigger, expansion, category=category)
        if not ok:
            self._dirty_lbl.setText(msg)
            return

        self._selected = trigger
        self._creating_new = False
        self._dirty = False
        self._dirty_lbl.setText("")
        self._save_btn.setEnabled(False)
        self._cancel_btn.setVisible(False)
        self._delete_btn.setVisible(True)
        self._editor_title.setText("Edit snippet")
        self._close_editor()

    def _on_cancel(self) -> None:
        if not self._dirty:
            return
        if not self._confirm_discard():
            return
        self._load_editor(self._selected)

    def _confirm_discard(self) -> bool:
        from PySide6.QtWidgets import QMessageBox

        ret = QMessageBox.question(
            self,
            "Discard changes?",
            "You have unsaved changes to this snippet. Discard them?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return ret == QMessageBox.StandardButton.Discard

    def _on_new(self) -> None:
        if self._dirty and not self._confirm_discard():
            return
        self._selected = "__new__"
        for card in self._cards.values():
            card.set_selected(False)
        self._load_editor("__new__")

    def _on_delete(self) -> None:
        if not self.snippets_manager or self._creating_new or not self._selected:
            return
        trig = self._selected
        if getattr(self, "_pending_delete", None) != trig:
            self._pending_delete = trig
            self._delete_btn.setText("Really delete?")
            QTimer.singleShot(3000, self._reset_delete)
            return
        self.snippets_manager.delete(trig)
        self._reset_delete()
        self._selected = None
        self._reload_list()
        self._load_editor(None)

    def _reset_delete(self) -> None:
        self._pending_delete = None
        self._delete_btn.setText("Delete")

    def _on_category(self, cat: str) -> None:
        if self._dirty and not self._confirm_discard():
            return
        self._category = cat
        self._reload_list()

    def _on_search(self, text: str) -> None:
        if self._dirty and not self._confirm_discard():
            return
        self._search = text.strip()
        if self._search and self._selected:
            self._selected = None
            self._load_editor(None)
        self._reload_list()

    # ── Import / export ───────────────────────────────────────────────────

    def _on_export(self) -> None:
        if not self.snippets_manager:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export snippets", "rota-snippets.json", "JSON (*.json)"
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.snippets_manager.export_json())
        except Exception as exc:
            logger.error("snippets_export_failed", error=str(exc))

    def _on_import(self) -> None:
        if not self.snippets_manager or (self._dirty and not self._confirm_discard()):
            return
        path, _ = QFileDialog.getOpenFileName(self, "Import snippets", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                self.snippets_manager.import_json(f.read())
        except Exception as exc:
            logger.error("snippets_import_failed", error=str(exc))
        self._selected = None
        self._reload_list()
        self._load_editor(None)

    # ── Public API (main_window calls refresh()) ──────────────────────────

    def refresh(self) -> None:
        """External refresh: rebuild list, keep selection when possible."""
        if self._dirty:
            return
        if self._selected not in self._all_entries():
            self._selected = None
            self._creating_new = False
            self._load_editor(None)
        self._reload_list()
