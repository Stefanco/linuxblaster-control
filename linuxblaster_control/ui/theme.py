"""The app's look: a dark audio-app theme with a teal accent (chosen by the user).

All colours live here. Widgets set an object name ("card", "nav") or a
"role" property ("heading", "note") and the style sheet does the rest.
"""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

BACKGROUND = "#14161a"
SURFACE = "#1b1e23"
CARD = "#22262d"
BORDER = "#2e333b"
TEXT = "#e7e9ec"
MUTED = "#9aa1ab"
DISABLED = "#5b616b"
ACCENT = "#22c7c7"
ACCENT_DARK = "#168f8f"


def apply_theme(app: QApplication) -> None:
    # Fusion draws the same on every desktop, so the style sheet looks the same too.
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(palette())
    app.setStyleSheet(style_sheet())


def palette() -> QPalette:
    colours = QPalette()
    roles = {
        QPalette.ColorRole.Window: BACKGROUND,
        QPalette.ColorRole.Base: SURFACE,
        QPalette.ColorRole.AlternateBase: CARD,
        QPalette.ColorRole.Button: SURFACE,
        QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.ButtonText: TEXT,
        QPalette.ColorRole.Highlight: ACCENT_DARK,
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.ToolTipBase: CARD,
        QPalette.ColorRole.ToolTipText: TEXT,
        QPalette.ColorRole.PlaceholderText: MUTED,
    }
    for role, colour in roles.items():
        colours.setColor(role, QColor(colour))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        colours.setColor(QPalette.ColorGroup.Disabled, role, QColor(DISABLED))
    return colours


def style_sheet() -> str:
    return f"""
QWidget {{ background: {BACKGROUND}; color: {TEXT}; font-size: 10pt; }}
QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QWidget#plain {{ background: transparent; }}
QLabel[role="heading"] {{ font-size: 12pt; font-weight: 600; background: transparent; }}
QLabel[role="title"] {{ font-size: 15pt; font-weight: 700; color: {ACCENT}; }}
QLabel[role="note"] {{ color: {MUTED}; font-style: italic; background: transparent; }}
QLabel[role="muted"] {{ color: {MUTED}; background: transparent; }}
QListWidget#nav {{ background: {SURFACE}; border: none; border-radius: 10px; padding: 6px; outline: 0; }}
QListWidget#nav::item {{ padding: 9px 12px; border-radius: 8px; }}
QListWidget#nav::item:selected {{ background: {ACCENT_DARK}; color: #ffffff; }}
QSlider {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; }}
QSlider::groove:vertical {{ width: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::add-page:vertical {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:vertical {{ background: {ACCENT}; width: 14px; height: 14px; margin: 0 -6px; border-radius: 7px; }}
QSlider::handle:disabled, QSlider::sub-page:horizontal:disabled, QSlider::add-page:vertical:disabled {{ background: {DISABLED}; }}
QComboBox, QPushButton {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; padding: 5px 10px; }}
QComboBox:hover, QPushButton:hover {{ border-color: {ACCENT}; }}
QComboBox:disabled, QPushButton:disabled {{ color: {DISABLED}; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; selection-background-color: {ACCENT_DARK}; }}
QScrollArea {{ border: none; }}
QCheckBox#autostart::indicator {{ width: 14px; height: 14px; border: 1px solid {MUTED}; border-radius: 4px; background: {SURFACE}; }}
QCheckBox#autostart::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QScrollBar:vertical {{ background: {BACKGROUND}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {ACCENT_DARK}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QStatusBar {{ color: {MUTED}; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER}; }}
"""
