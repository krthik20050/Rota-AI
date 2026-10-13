# Rota desktop design

Warm light product UI. Tokens live in `desktop/ui/styles/tokens.py`; Qt styles
consume the same contract. Background #F7F5F0, surface #FFFEFB, sidebar #EFEEE8,
text #242923, secondary #555C53, accent #365B43. Error #A13C32; focus #426DAB.
Use Segoe UI on Windows and Qt's system sans on other platforms. Body 14 logical
pixels; headings 26; captions at least 12. Spacing follows a 4/8 scale. Controls
use 6px radii and minimum 32px height; sections 12px. Shadows reserved for floating
surfaces. No decorative gradients or page-load animations.

Hub: Home, History, Dictionary, Snippets; Insights is a secondary existing tool.
Settings and Help sit beneath a separate utility group. Default 1060x720,
minimum 860x600. Content scrolls vertically when needed. Bar remains a small,
focus-preserving native window with restrained state motion. Reduced motion
is a persisted preference. Every visible control has a keyboard path.
