"""Onboarding structure layered over the shared native widget theme."""

from ui.styles.main_window_qss import ROTA_QSS
from ui.styles.tokens import COLORS

ONBOARDING_QSS = (
    ROTA_QSS
    + f"""
QFrame#OBContainer {{ background: {COLORS["background"]}; border: none; }}
QFrame#DotActive {{ background: {COLORS["accent"]}; border-radius: 3px; }}
QFrame#DotInactive {{ background: {COLORS["border_strong"]}; border-radius: 3px; }}
QKeySequenceEdit {{ background: {COLORS["surface"]}; border: 1px solid {COLORS["border"]}; border-radius: 6px; padding: 8px; }}
QKeySequenceEdit:focus {{ border: 2px solid {COLORS["focus_ring"]}; }}
QProgressBar {{ background: {COLORS["surface_secondary"]}; border: 1px solid {COLORS["border"]}; border-radius: 4px; min-height: 14px; }}
QProgressBar::chunk {{ background: {COLORS["accent"]}; border-radius: 3px; }}
"""
)
