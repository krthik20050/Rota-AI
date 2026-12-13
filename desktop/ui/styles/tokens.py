"""Rota's shared desktop design contract. Logical pixels scale with Qt DPI."""

COLORS = {
    "background": "#F6F7FB",
    "surface": "#FFFFFF",
    "surface_secondary": "#EEF0F8",
    "surface_hover": "#E7E8F5",
    "surface_active": "#E6E2FF",
    "border": "#E1E3EF",
    "border_strong": "#AFB4CA",
    "text_primary": "#1D2036",
    "text_secondary": "#515873",
    "text_tertiary": "#636B84",
    "accent": "#5943CE",
    "accent_hover": "#4530AC",
    "success": "#12765F",
    "warning": "#966000",
    "error": "#BE3549",
    "focus_ring": "#6D57DE",
}
SPACE = (0, 4, 8, 12, 16, 24, 32, 40, 48)
FONT_SIZE = {"small": 12, "body": 14, "label": 14, "section": 16, "title": 26}
RADIUS = {"control": 6, "section": 12, "window": 12, "bar": 18}
MOTION = {"instant": 0, "fast": 120, "state": 180, "dismiss": 700}
EASING = "OutCubic"
LAYERS = {"hub": 0, "popover": 1, "bar": 2, "notice": 3}
SHADOW = {"none": 0, "floating_blur": 12, "floating_alpha": 24}
