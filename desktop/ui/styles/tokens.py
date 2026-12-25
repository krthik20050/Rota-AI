"""Rota's shared desktop design contract. Logical pixels scale with Qt DPI."""

COLORS = {
    "input": "#272620",
    "selection": "#4a493f",
    "action": "#99d9a3",
    "action_text": "#142E29",
    "background": "#191a17",
    "surface": "#24241f",
    "surface_secondary": "#2c2b25",
    "surface_hover": "#393830",
    "surface_active": "#444338",
    "border": "#393830",
    "border_strong": "#827c6f",
    "text_primary": "#f9f0e3",
    "text_secondary": "#e2d9c9",
    "text_tertiary": "#bcb6a7",
    "accent": "#f8eacf",
    "accent_hover": "#e9d6b4",
    "success": "#78E0AF",
    "warning": "#F8C979",
    "error": "#FF8C91",
    "focus_ring": "#B8DFD9",
}
SPACE = (0, 4, 8, 12, 16, 24, 32, 40, 48)
FONT_SIZE = {"small": 12, "body": 14, "label": 14, "section": 16, "title": 26}
RADIUS = {"control": 6, "section": 12, "window": 12, "bar": 18}
MOTION = {"instant": 0, "fast": 120, "state": 180, "dismiss": 700}
EASING = "OutCubic"
LAYERS = {"hub": 0, "popover": 1, "bar": 2, "notice": 3}
SHADOW = {"none": 0, "floating_blur": 12, "floating_alpha": 24}


def desktop_palette(base):
    """Cover native views and popup surfaces that Qt style sheets don't paint."""
    from PySide6.QtGui import QColor, QPalette

    palette = QPalette(base)
    role = QPalette.ColorRole
    for key, token in {
        role.Window: "background",
        role.WindowText: "text_primary",
        role.Base: "input",
        role.AlternateBase: "surface",
        role.Text: "text_primary",
        role.Button: "surface_secondary",
        role.ButtonText: "text_primary",
        role.PlaceholderText: "text_tertiary",
        role.Highlight: "selection",
        role.HighlightedText: "text_primary",
        role.ToolTipBase: "surface",
        role.ToolTipText: "text_primary",
    }.items():
        palette.setColor(key, QColor(COLORS[token]))
    for key in (role.Text, role.WindowText, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, key, QColor(COLORS["text_tertiary"]))
    return palette
