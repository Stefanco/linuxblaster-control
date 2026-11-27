from linuxblaster_control.ui.controls import ChoiceBox, SwitchButton, ValueSlider


def decibels(value):
    return f"{value:+.1f} dB"


def test_slider_is_disabled_until_the_device_reports(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    assert not slider.isEnabled()
    slider.set_value(3.0)
    assert slider.isEnabled()
    assert slider.value_text.text() == "+3.0 dB"


def test_device_updates_do_not_emit(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    chosen = []
    slider.value_chosen.connect(chosen.append)
    slider.set_value(3.0)
    assert chosen == []


def test_user_moves_emit_the_value(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    slider.set_value(0.0)
    chosen = []
    slider.value_chosen.connect(chosen.append)
    slider.slider.setValue(slider.slider.value() + 2)  # two steps of 0.5 dB
    assert chosen == [1.0]


def test_device_updates_wait_while_dragging(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    slider.set_value(0.0)
    slider.slider.setSliderDown(True)
    slider.set_value(5.0)
    assert slider.value_text.text() == "+0.0 dB"
    slider.slider.setSliderDown(False)  # emits sliderReleased
    assert slider.value_text.text() == "+5.0 dB"


def test_unavailable_stays_disabled(qtbot):
    slider = ValueSlider("Bass", 0.0, 1.0, 0.01, lambda v: f"{round(v * 100)} %")
    qtbot.addWidget(slider)
    slider.set_value(0.5)
    slider.set_available(False)
    assert not slider.isEnabled()
    slider.set_available(True)
    assert slider.isEnabled()


def test_switch(qtbot):
    switch = SwitchButton("Bass")
    qtbot.addWidget(switch)
    chosen = []
    switch.value_chosen.connect(chosen.append)
    switch.set_value(1.0)
    assert switch.isChecked() and chosen == []
    switch.click()
    assert chosen == [0.0]


def test_choice(qtbot):
    choice = ChoiceBox("Output", {0x02: "Speakers", 0x04: "Headphones"})
    qtbot.addWidget(choice)
    chosen = []
    choice.value_chosen.connect(chosen.append)
    choice.set_value(0x04)
    assert choice.combo.currentText() == "Headphones" and chosen == []
    choice.combo.activated.emit(0)  # what Qt sends when the user picks the first item
    assert chosen == [0x02]


def test_choice_with_an_unknown_code_says_so(qtbot):
    choice = ChoiceBox("Output", {0x02: "Speakers", 0x04: "Headphones"})
    qtbot.addWidget(choice)
    choice.set_value(0x03)
    assert choice.combo.currentIndex() == -1
    assert choice.combo.placeholderText() == "Unknown (0x03)"
    assert choice.isEnabled()


def test_choice_leaves_the_placeholder_when_the_code_is_known_again(qtbot):
    choice = ChoiceBox("Output", {0x02: "Speakers", 0x04: "Headphones"})
    qtbot.addWidget(choice)
    choice.set_value(0x03)
    choice.set_value(0x02)
    assert choice.combo.currentText() == "Speakers"


def test_a_value_chosen_after_a_pending_update_wins(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    slider.set_value(0.0)
    slider.slider.setSliderDown(True)
    slider.set_value(5.0)  # arrives while dragging
    slider.slider.setValue(slider.slider.value() + 2)  # the user then moves on: +1.0 dB
    slider.slider.setSliderDown(False)
    assert slider.value_text.text() == "+1.0 dB"


def test_an_update_after_the_last_choice_is_shown_on_release(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    slider.set_value(0.0)
    slider.slider.setSliderDown(True)
    slider.slider.setValue(slider.slider.value() + 2)
    slider.set_value(5.0)  # the device answers after the user's last move
    slider.slider.setSliderDown(False)
    assert slider.value_text.text() == "+5.0 dB"


def test_switch_is_drawn_as_a_toggle_and_clickable_everywhere(qtbot):
    from PySide6.QtCore import QPoint

    switch = SwitchButton("Bass")
    qtbot.addWidget(switch)
    switch.set_value(0.0)
    switch.resize(switch.sizeHint())
    assert switch.sizeHint().width() > 36  # the track plus the text
    assert switch.hitButton(QPoint(switch.width() - 2, switch.height() // 2))
    switch.grab()  # painting must not fail


def test_vertical_slider(qtbot):
    from PySide6.QtCore import Qt

    slider = ValueSlider("62", -12.0, 12.0, 0.5, decibels, layout="column")
    qtbot.addWidget(slider)
    assert slider.slider.orientation() == Qt.Orientation.Vertical
    slider.set_value(0.0)
    chosen = []
    slider.value_chosen.connect(chosen.append)
    slider.slider.setValue(slider.slider.value() + 2)
    assert chosen == [1.0]


def test_stacked_slider_puts_the_slider_on_its_own_row(qtbot):
    from PySide6.QtWidgets import QVBoxLayout

    slider = ValueSlider("Surround distance (experimental)", 10.0, 300.0, 0.5, decibels, layout="stacked")
    qtbot.addWidget(slider)
    assert isinstance(slider.layout(), QVBoxLayout)
    assert slider.layout().itemAt(1).widget() is slider.slider  # row 1: label + value, row 2: slider


def test_switch_paints_with_keyboard_focus(qtbot):
    switch = SwitchButton("Bass")
    qtbot.addWidget(switch)
    switch.set_value(1.0)
    switch.show()
    switch.setFocus()
    qtbot.waitUntil(switch.hasFocus)
    switch.resize(switch.sizeHint())
    assert not switch.grab().isNull()
    assert switch.minimumSizeHint() == switch.sizeHint()


def test_unknown_slider_layout_is_refused(qtbot):
    import pytest

    with pytest.raises(ValueError):
        ValueSlider("x", 0.0, 1.0, 0.1, decibels, layout="diagonal")
