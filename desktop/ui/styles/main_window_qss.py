"""Shared Rota widget styles. Native controls retain keyboard semantics."""

from pathlib import Path

from ui.styles.tokens import COLORS as C

ASSETS = (Path(__file__).resolve().parents[2] / "assets").as_posix()

CLR_ACCENT = C["accent"]
CLR_BASE = C["background"]
CLR_ERROR = C["error"]
CLR_WARNING = C["warning"]
RADIUS_CONTAINER = "12px"
SIDEBAR_W = 184

ROTA_QSS = f"""
QWidget {{ color: {C["text_primary"]}; font-family: 'Segoe UI'; font-size: 15px; }}
QFrame#MainContainer, QDialog {{ background: {C["surface"]}; border: 1px solid {C["border"]}; border-radius: 12px; }}
QPushButton {{ font-size: 15px; }}
QFrame#Sidebar {{ background: {C["surface"]}; border-bottom-left-radius: 12px; }}
QFrame#Sidebar QPushButton {{ text-align: left; padding: 0 12px; min-height: 40px; border-radius: 8px; }}
QFrame#Sidebar QPushButton:hover, QFrame#Sidebar QPushButton:checked {{ background: #444338; }}
QStackedWidget#Pages {{ background: {C["background"]}; border: none; padding: 0px; }}
QLabel#Keycap {{ color: #F5F3EF; background: #302F2E; border: 1px solid #595754; border-bottom: 3px solid #595754; border-radius: 8px; padding: 6px 12px; font-size: 16px; font-weight: 500; }}
QLabel#Editorial {{ color: #fffbec; font-family: Georgia; font-size: 27px; }}
QLabel#BannerBody {{ color: #fffdf5; font-size: 15px; }}
QFrame#Timeline {{ border: 1px solid #343434; border-radius: 18px; }}
QLabel#LatestText {{ color: #ebe9e5; font-size: 16px; }}
QFrame#Rule {{ background: #444338; max-height: 1px; min-height: 1px; }}
QLabel#ReadyTitle {{ font-size: 25px; font-weight: 650; }}
QPushButton#CompareOriginal:checked {{ color: {C["accent"]}; border-color: {C["accent"]}; }}
QFrame#TitleBar {{ background: {C["background"]}; border-bottom: 1px solid #393830; }}
QLabel {{ background: transparent; border: none; }}
QLabel#Wordmark {{ font-size: 22px; font-weight: 600; }}
QLabel#Brand {{ font-size: 24px; font-weight: 600; }}
QLabel#PageTitle, QLabel#StepTitle {{ font-size: 28px; font-weight: 600; }}
QLabel#Subtitle, QLabel#StepBody, QLabel#FieldDesc, QLabel#FieldHint {{ color: {C["text_secondary"]}; }}
QLabel#SectionLabel, QLabel#NavGroup {{ color: {C["text_tertiary"]}; font-size: 12px; font-weight: 600; }}
QLabel#SectionTitle, QLabel#SectionHeading, QLabel#SettingsPageTitle {{ font-size: 16px; font-weight: 600; }}
QLabel#StatusPill, QLabel#StatusIndicator {{ color: {C["accent"]}; font-size: 12px; font-weight: 600; }}
QLabel#ShortcutKey {{ background: {C["surface"]}; border: 1px solid {C["border_strong"]}; border-radius: 6px; padding: 8px 16px; font-size: 20px; font-weight: 600; }}
QLabel#ShortcutHint {{ color: {C["text_secondary"]}; font-size: 12px; }}
QFrame#Section, QFrame#ActivationSection, QFrame#SettingsPageSection, QFrame#TranscriptRow {{ background: {C["surface"]}; border: 1px solid {C["border"]}; border-radius: 12px; }}
QFrame#InlineNotice {{ background: {C["surface_secondary"]}; border: 1px solid {C["border"]}; border-radius: 6px; }}
QPushButton {{ background: #30302F; color: #F4F6F5; border: 1px solid #414140; border-radius: 8px; padding: 8px 16px; min-height: 18px; font-weight: 500; }}
QPushButton:hover {{ background: #3B3B3A; border-color: {C["border_strong"]}; }}
QPushButton:pressed {{ background: #1C2023; border-color: #61726C; }}
QPushButton:focus, QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QCheckBox:focus {{ border: 2px solid {C["focus_ring"]}; }}
QPushButton:disabled {{ color: {C["text_tertiary"]}; background: {C["surface_secondary"]}; }}
QPushButton#PrimaryButton, QPushButton#SettingsSaveBtn, QPushButton#AddWordBtn, QPushButton#NextBtn {{ color: {C["surface"]}; background: {C["accent"]}; border-color: {C["accent"]}; font-weight: 600; }}
QPushButton#PrimaryButton:hover, QPushButton#SettingsSaveBtn:hover, QPushButton#AddWordBtn:hover, QPushButton#NextBtn:hover {{ background: {C["accent_hover"]}; }}
QPushButton#PrimaryButton:disabled, QPushButton#NextBtn:disabled {{ color: {C["text_tertiary"]}; background: {C["surface_secondary"]}; border-color: {C["border"]}; }}
QPushButton#TabToggleBtn:checked {{ color: {C["accent"]}; background: {C["surface_active"]}; border-color: {C["accent"]}; }}
QPushButton#NavBtn, QPushButton#SettingsNavBtn {{ background: transparent; border: 1px solid transparent; text-align: left; padding: 9px 12px; }}
QPushButton#NavBtn:hover, QPushButton#SettingsNavBtn:hover {{ background: {C["surface_hover"]}; }}
QPushButton#NavBtn:checked, QPushButton#SettingsNavBtn:checked {{ background: {C["surface_active"]}; color: {C["accent"]}; font-weight: 600; }}
QPushButton#NavBtn:focus, QPushButton#SettingsNavBtn:focus {{ border: 2px solid {C["focus_ring"]}; }}
QPushButton#TextButton {{ background: transparent; border-color: transparent; color: {C["accent"]}; text-align: left; }}
QPushButton#WinBtn, QPushButton#MaxBtn, QPushButton#CloseBtn {{ background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 0; }}
QPushButton#WinBtn:hover, QPushButton#MaxBtn:hover {{ background: #3A4248; border-color: #657178; }}
QPushButton#CloseBtn:hover {{ background: #B9273E; border-color: #D43F55; }}
QPushButton#WinBtn:pressed, QPushButton#MaxBtn:pressed {{ background: #141618; }}
QPushButton#CloseBtn:pressed {{ background: #941E30; }}
QPushButton#PrimaryButton:pressed, QPushButton#SettingsSaveBtn:pressed, QPushButton#AddWordBtn:pressed, QPushButton#NextBtn:pressed {{ background: #C6DBD7; border-color: #C6DBD7; }}
QPushButton#PrimaryButton:checked {{ background: #D0EAE6; color: #122E25; border-color: #A8CCC5; }}
QPushButton#PrimaryButton:focus, QPushButton#SettingsSaveBtn:focus, QPushButton#NextBtn:focus, QPushButton#AddWordBtn:focus {{ border: 2px solid #FFFFFF; }}
QPushButton#WinBtn:focus, QPushButton#MaxBtn:focus, QPushButton#CloseBtn:focus, QPushButton#TextButton:focus {{ border: 2px solid #FBF9F5; }}
QLineEdit, QTextEdit, QComboBox, QSpinBox, QFontComboBox {{ background: {C["surface"]}; border: 1px solid {C["border_strong"]}; border-radius: 6px; padding: 8px; selection-background-color: {C["surface_active"]}; selection-color: {C["text_primary"]}; }}
QLineEdit, QTextEdit {{ placeholder-text-color: {C["text_tertiary"]}; }}
QComboBox::drop-down {{ width: 28px; border: none; }}
QComboBox::down-arrow {{ image: url("{ASSETS}/chevron.svg"); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {C["surface"]}; color: {C["text_primary"]}; border: 1px solid {C["border_strong"]}; selection-background-color: {C["selection"]}; selection-color: {C["text_primary"]}; outline: none; }}
QComboBox QAbstractItemView::item {{ padding: 6px 10px; }}
QComboBox QAbstractItemView::item:selected {{ background: {C["selection"]}; color: {C["text_primary"]}; }}
QCheckBox {{ spacing: 8px; padding: 4px; border: 2px solid transparent; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {C["border_strong"]}; border-radius: 4px; background: {C["surface"]}; }}
QCheckBox::indicator:checked {{ image: url("{ASSETS}/tick.svg"); background: {C["action"]}; border-color: {C["action"]}; }}
QCheckBox::indicator:disabled {{ border-color: {C["border"]}; background: {C["surface_hover"]}; }}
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
QFrame#WordChip {{ background: transparent; border-bottom: 1px solid {C["border"]}; }}
QPushButton#WordChipDeleteBtn {{ color: {C["text_tertiary"]}; background: transparent; border: 2px solid transparent; padding: 0; font-size: 20px; }}
QPushButton#WordChipDeleteBtn:focus {{ border-color: {C["focus_ring"]}; }}
QPushButton#WordChipDeleteBtn:hover {{ color: {C["error"]}; background: {C["surface_hover"]}; }}
"""

ROTA_QSS += """
QLabel#LandscapeTitle,QLabel#GuideTitle,QLabel#Editorial {font-family:Georgia; font-size:40px; font-weight:600;color:#fcf1df;}
QLabel#GuideTitle {font-size:30px;}
QLabel#Editorial {font-size:36px;}
QLabel#LandscapeCaption,QLabel#BannerBody {font-size:17px;color:#fff5e6;}
QLabel#SectionHeading {font-size:22px;}
QLabel#DateHeading {font-size:16px;color:#d9cda7;font-weight:600;}
QLabel#StatusPill {font-size:15px;font-weight:400;color:#fff5e6;}
QLineEdit#HubSearch {border:1px solid #877f70; padding:3px 10px; border-radius:7px;background:#272620;}
QPushButton#Question,QPushButton#Entry {background:transparent;border:none;border-radius:0;border-bottom:1px solid #666154;text-align:left;padding:9px;}
QPushButton#Entry:checked,QPushButton#Entry:hover,QPushButton#Question:hover {background:#444338;border-radius:7px;}
QPushButton#Plain {background:transparent;border:none;padding:6px;color:#fbf1df;}
QPushButton#Plain:hover,QPushButton#Plain:focus {background:#413f35;}
QFrame#Timeline {background:transparent;border:none;}
QFrame#Rule {background:#686250;}
QMenu {background:#282720;color:#fff5e6;padding:5px;}
QMenu::item {padding:6px 14px;}
QMenu::item:selected {background:#444338;}
"""

ROTA_QSS += """
QFrame#Ledger {border:none;border-bottom:1px solid #615e52;}
QPushButton#Filter {border:none;background:transparent;border-radius:0;}
QPushButton#Filter:checked {border-bottom:2px solid #f8eacf;}
QPushButton#Filter:hover {background:#393830;}
"""

ROTA_QSS += """
QPushButton#Mode {border-radius:4px;border:1px solid #898374;min-width:122px;background:#22221f;}
QPushButton#Mode:checked {background:#f8eacf;color:#191a17;}
"""

ROTA_QSS += f'''
QCheckBox#PauseSwitch::indicator {{width:40px;height:20px;border:none;background:transparent;image:url("{ASSETS}/toggle-off.svg");}}
QCheckBox#PauseSwitch::indicator:checked {{image:url("{ASSETS}/toggle-on.svg");}}
QPushButton#Plain::menu-indicator {{image:none;}}
QFrame#Sidebar QPushButton {{font-size:16px;}}
'''
