"""Rota's shared desktop design contract. Logical pixels scale with Qt DPI."""

COLORS = {
    "background": "#F7F5F0",
    "surface": "#FFFEFB",
    "surface_secondary": "#EFEEE8",
    "surface_hover": "#E8E7DF",
    "surface_active": "#E0E9E1",
    "border": "#DDDCD3",
    "border_strong": "#AEAEA2",
    "text_primary": "#242923",
    "text_secondary": "#555C53",
    "text_tertiary": "#687065",
    "accent": "#365B43",
    "accent_hover": "#294A35",
    "success": "#356343",
    "warning": "#86601A",
    "error": "#A13C32",
    "focus_ring": "#426DAB",
}
SPACE = (0, 4, 8, 12, 16, 24, 32, 40, 48)
FONT_SIZE = {"small": 12, "body": 14, "label": 14, "section": 16, "title": 26}
RADIUS = {"control": 6, "section": 12, "window": 12, "bar": 18}
MOTION = {"instant": 0, "fast": 120, "state": 180, "dismiss": 700}
EASING = "OutCubic"
LAYERS = {"hub": 0, "popover": 1, "bar": 2, "notice": 3}
SHADOW = {"none": 0, "floating_blur": 12, "floating_alpha": 24}
