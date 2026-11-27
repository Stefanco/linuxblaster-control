from PySide6.QtWidgets import QLabel


def test_qt_works(qtbot):
    label = QLabel("hello")
    qtbot.addWidget(label)
    assert label.text() == "hello"
