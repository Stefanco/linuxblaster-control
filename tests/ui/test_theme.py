from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication

from linuxblaster_control.ui import theme


def test_apply_theme(qtbot):
    app = QApplication.instance()
    theme.apply_theme(app)
    assert theme.ACCENT in app.styleSheet()
    assert app.palette().color(QPalette.ColorRole.Window).name() == theme.BACKGROUND
    # With a style sheet set, app.style() is Qt's sheet wrapper (empty name); look under it.
    sheet = app.styleSheet()
    app.setStyleSheet("")
    assert app.style().name().lower() == "fusion"
    app.setStyleSheet(sheet)


def test_roles_are_styled():
    sheet = theme.style_sheet()
    for selector in ('QFrame#card', 'QLabel[role="heading"]', 'QLabel[role="note"]', "QListWidget#nav"):
        assert selector in sheet


def test_no_focus_frame_in_navigation_and_dark_scrollbars():
    sheet = theme.style_sheet()
    assert "outline: 0" in sheet
    assert "QScrollBar" in sheet
