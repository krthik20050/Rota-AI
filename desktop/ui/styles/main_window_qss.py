"""Shared Rota widget styles. Native controls retain keyboard semantics."""

from ui.styles.tokens import COLORS as C

CLR_ACCENT = C["accent"]
CLR_BASE = C["background"]
CLR_ERROR = C["error"]
CLR_WARNING = C["warning"]
RADIUS_CONTAINER = "12px"
SIDEBAR_W = 204

ROTA_QSS = f"""
QWidget {{ color: {C["text_primary"]}; font-family: 'Segoe UI'; font-size: 14px; }}
QFrame#MainContainer, QDialog {{ background: {C["background"]}; border: 1px solid {C["border"]}; border-radius: 12px; }}
QFrame#Sidebar {{ background: #191B32; border-bottom-left-radius: 12px; }}
QFrame#Sidebar QLabel#Brand {{ color: #FFFFFF; font-size: 30px; font-weight: 700; }}
QFrame#Sidebar QLabel#StatusPill {{ color: #99EBD6; }}
QFrame#Sidebar QLabel#NavGroup {{ color: #ADAFCB; padding: 8px 0; }}
QFrame#Sidebar QPushButton {{ color: #DBDDF5; border-radius: 10px; }}
QFrame#Sidebar QPushButton:hover {{ background: #2D304C; }}
QFrame#Sidebar QPushButton:checked {{ background: #5143B2; color: #FFFFFF; }}
QWidget#PageContent QFrame#ActivationSection {{ background: #EAE7FF; border: 1px solid #DDD7FF; border-radius: 18px; }}
QFrame#ActivationSection QLabel#ShortcutKey {{ color: #FFFFFF; background: #322969; border: none; border-radius: 10px; }}
QLabel#LatestText {{ background: #FFFFFF; border: 1px solid #E1E3EF; border-radius: 14px; padding: 20px; font-size: 17px; }}

QFrame#TitleBar {{ background: {C["background"]}; }}
QLabel {{ background: transparent; border: none; }}
QLabel#Brand {{ font-size: 24px; font-weight: 600; }}
QLabel#PageTitle, QLabel#StepTitle {{ font-size: 30px; font-weight: 700; }}
QLabel#Subtitle, QLabel#StepBody, QLabel#FieldDesc, QLabel#FieldHint {{ color: {C["text_secondary"]}; }}
QLabel#SectionLabel, QLabel#NavGroup {{ color: {C["text_tertiary"]}; font-size: 12px; font-weight: 600; }}
QLabel#SectionTitle, QLabel#SectionHeading, QLabel#SettingsPageTitle {{ font-size: 16px; font-weight: 600; }}
QLabel#StatusPill, QLabel#StatusIndicator {{ color: {C["accent"]}; font-size: 12px; font-weight: 600; }}
QLabel#ShortcutKey {{ background: {C["surface"]}; border: 1px solid {C["border_strong"]}; border-radius: 6px; padding: 8px 16px; font-size: 20px; font-weight: 600; }}
QLabel#ShortcutHint {{ color: {C["text_secondary"]}; font-size: 12px; }}
QFrame#Section, QFrame#ActivationSection, QFrame#SettingsPageSection, QFrame#TranscriptRow {{ background: {C["surface"]}; border: 1px solid {C["border"]}; border-radius: 12px; }}
QFrame#InlineNotice {{ background: {C["surface_secondary"]}; border: 1px solid {C["border"]}; border-radius: 6px; }}
QPushButton {{ background: {C["surface"]}; color: {C["text_primary"]}; border: 1px solid {C["border"]}; border-radius: 9px; padding: 8px 14px; min-height: 18px; }}
QPushButton:hover {{ background: {C["surface_hover"]}; border-color: {C["border_strong"]}; }}
QPushButton:pressed {{ background: {C["surface_active"]}; }}
QPushButton:focus, QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QCheckBox:focus {{ border: 2px solid {C["focus_ring"]}; }}
QPushButton:disabled {{ color: {C["text_tertiary"]}; background: {C["surface_secondary"]}; }}
QPushButton#PrimaryButton, QPushButton#SettingsSaveBtn, QPushButton#AddWordBtn, QPushButton#NextBtn {{ color: {C["surface"]}; background: {C["accent"]}; border-color: {C["accent"]}; font-weight: 600; }}
QPushButton#PrimaryButton:hover, QPushButton#SettingsSaveBtn:hover, QPushButton#AddWordBtn:hover, QPushButton#NextBtn:hover {{ background: {C["accent_hover"]}; }}
QPushButton#PrimaryButton:disabled, QPushButton#NextBtn:disabled {{ color: {C["text_tertiary"]}; background: {C["surface_secondary"]}; border-color: {C["border"]}; }}
QPushButton#NavBtn, QPushButton#SettingsNavBtn {{ background: transparent; border: 1px solid transparent; text-align: left; padding: 9px 12px; }}
QPushButton#NavBtn:hover, QPushButton#SettingsNavBtn:hover {{ background: {C["surface_hover"]}; }}
QPushButton#NavBtn:checked, QPushButton#SettingsNavBtn:checked {{ background: {C["surface_active"]}; color: {C["accent"]}; font-weight: 600; }}
QPushButton#NavBtn:focus, QPushButton#SettingsNavBtn:focus {{ border: 2px solid {C["focus_ring"]}; }}
QPushButton#TextButton {{ background: transparent; border-color: transparent; color: {C["accent"]}; text-align: left; }}
QPushButton#WinBtn, QPushButton#MaxBtn, QPushButton#CloseBtn {{ background: transparent; border: none; padding: 0; color: {C["text_secondary"]}; }}
QPushButton#CloseBtn:hover {{ background: {C["error"]}; color: {C["surface"]}; }}
QPushButton#WinBtn:hover, QPushButton#MaxBtn:hover {{ background: {C["surface_hover"]}; }}
QLineEdit, QTextEdit, QComboBox, QSpinBox, QFontComboBox {{ background: {C["surface"]}; border: 1px solid {C["border_strong"]}; border-radius: 6px; padding: 8px; selection-background-color: {C["surface_active"]}; selection-color: {C["text_primary"]}; }}
QComboBox QAbstractItemView {{ background: {C["surface"]}; color: {C["text_primary"]}; selection-background-color: {C["surface_active"]}; selection-color: {C["text_primary"]}; }}
QCheckBox {{ spacing: 8px; padding: 4px; border: 2px solid transparent; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {C["border_strong"]}; border-radius: 4px; background: {C["surface"]}; }}
QCheckBox::indicator:checked {{ background: {C["accent"]}; border-color: {C["accent"]}; }}
QScrollArea, QStackedWidget {{ background: transparent; border: none; }}
QWidget#PageContent, QWidget#HistoryContent, QWidget#ListContainer {{ background: {C["background"]}; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 4px; }}
QScrollBar::handle:vertical {{ background: {C["border_strong"]}; border-radius: 2px; min-height: 32px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QToolTip, QMenu {{ background: {C["surface"]}; color: {C["text_primary"]}; border: 1px solid {C["border"]}; padding: 8px; }}
QMenu::item {{ padding: 8px 20px; }}
QMenu::item:selected {{ background: {C["surface_active"]}; }}
QMenu::separator {{ height: 1px; background: {C["border"]}; margin: 4px 8px; }}
QLabel#EmptyTitle {{ font-size: 18px; font-weight: 600; }}
QLabel#DictCountBadge, QLabel#PromptBadge {{ color: {C["accent"]}; background: {C["surface_active"]}; padding: 4px 8px; border-radius: 6px; font-size: 12px; }}
QPushButton#TabToggleBtn:checked, QPushButton#SettingsCategoryBtn:checked {{ background: {C["surface_active"]}; color: {C["accent"]}; font-weight: 600; }}
QLabel#FieldLabel {{ font-weight: 600; }}
QLabel#SectionDesc {{ color: {C["text_secondary"]}; font-size: 12px; }}
QLabel#HotkeyPill, QLabel#FontPreview {{ background: {C["surface_secondary"]}; padding: 8px 12px; border-radius: 6px; }}
"""

ROTA_QSS += f"""
QFrame#StatCard, QFrame#InsightCard, QFrame#ArchetypeCard {{ background: {C["surface"]}; border: 1px solid {C["border"]}; border-radius: 12px; }}
QLabel#StatTitle {{ color: {C["text_secondary"]}; font-size: 12px; }}
QLabel#StatValue {{ color: {C["text_primary"]}; font-size: 26px; font-weight: 600; }}
QLabel#InfoBtn {{ color: {C["text_secondary"]}; border: 1px solid {C["border_strong"]}; border-radius: 7px; font-size: 12px; qproperty-alignment: AlignCenter; }}
QFrame#WordChip {{ background: {C["surface"]}; border: 1px solid {C["border"]}; border-radius: 6px; }}
QPushButton#WordChipDeleteBtn {{ color: {C["text_secondary"]}; background: transparent; border: none; padding: 2px; }}
QPushButton#WordChipDeleteBtn:hover {{ color: {C["error"]}; background: {C["surface_hover"]}; }}
"""
