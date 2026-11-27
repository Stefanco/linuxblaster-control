import pytest
from PySide6.QtWidgets import QApplication

from linuxblaster_control.eq.presets import BUILT_IN, load_user_presets, preset_changes, save_user_preset
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.ui.effect_card import EffectCard
from linuxblaster_control.ui.eq_panel import CUSTOM, EqPanel

from tests.ui.test_panes import FakeController

METAL = next(preset for preset in BUILT_IN if preset.name == "Metal")


def device_values(**changes):
    values = {key: 0.0 for key in FEATURES}
    values.update(changes)
    return values


def make(qtbot, tmp_path, ask_name=lambda: None, confirm=lambda text: True):
    controller = FakeController()
    panel = EqPanel(controller, presets_dir=tmp_path, ask_name=ask_name, confirm=confirm)
    qtbot.addWidget(panel)
    return panel, controller


def test_lists_built_in_and_user_presets(qtbot, tmp_path):
    save_user_preset("My Metal", -4.0, (4.5,) + (0.0,) * 9, tmp_path)
    panel, _ = make(qtbot, tmp_path)
    names = [panel.presets.itemText(index) for index in range(panel.presets.count())]
    assert names[:6] == ["Flat", "Rock", "Alternative", "Punk", "Metal", "Loudness"]
    assert names[6:] == ["My Metal"]


def test_picking_a_preset_applies_it(qtbot, tmp_path):
    panel, controller = make(qtbot, tmp_path)
    panel.presets.activated.emit(4)  # Metal
    assert controller.calls == [("apply_changes", preset_changes(METAL))]


def test_device_values_select_the_matching_preset(qtbot, tmp_path):
    panel, _ = make(qtbot, tmp_path)
    panel.show_values(device_values(**preset_changes(METAL)))
    assert panel.presets.currentText() == "Metal"
    assert panel.controls["eq_31hz"].value_text.text() == "+6.0 dB"
    panel.show_values(device_values(**{**preset_changes(METAL), "eq_62hz": 0.5}))
    assert panel.presets.currentIndex() == -1
    assert panel.presets.placeholderText() == CUSTOM


def test_save_current_as_a_preset(qtbot, tmp_path):
    panel, controller = make(qtbot, tmp_path, ask_name=lambda: "Quiet Metal")
    panel.show_values(device_values(eq=1.0, eq_preamp=-2.0, eq_31hz=2.0))
    panel.save_button.click()
    assert "Quiet Metal" in [panel.presets.itemText(index) for index in range(panel.presets.count())]


def test_save_waits_for_the_device_values(qtbot, tmp_path):
    panel, _ = make(qtbot, tmp_path, ask_name=lambda: "Early")
    panel.set_available(True)
    assert not panel.save_button.isEnabled()
    messages = []
    panel.message.connect(messages.append)
    panel._save_current()  # even if called directly
    assert load_user_presets(tmp_path) == ([], []) and "not known" in messages[0]
    panel.show_values(device_values())
    assert panel.save_button.isEnabled()


def test_the_mouse_wheel_does_not_apply_a_preset(qtbot, tmp_path):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent

    panel, controller = make(qtbot, tmp_path)
    panel.show()
    event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(panel.presets, event)
    assert controller.calls == []


def test_overwriting_a_preset_asks_first(qtbot, tmp_path):
    save_user_preset("Mine", -1.0, (0.0,) * 10, tmp_path)
    asked = []
    answer = [False]
    panel, _ = make(qtbot, tmp_path, ask_name=lambda: "mine", confirm=lambda text: asked.append(text) or answer[0])
    panel.show_values(device_values(eq_preamp=-2.0))
    panel.save_button.click()
    assert len(asked) == 1 and "Mine" in asked[0]
    assert [preset.preamp for preset in load_user_presets(tmp_path)[0]] == [-1.0]  # declined: untouched
    answer[0] = True
    panel.save_button.click()
    saved = load_user_presets(tmp_path)[0]
    assert [(preset.name, preset.preamp) for preset in saved] == [("mine", -2.0)]


def test_saving_a_new_name_does_not_ask(qtbot, tmp_path):
    panel, _ = make(qtbot, tmp_path, ask_name=lambda: "Fresh", confirm=lambda text: pytest.fail("asked"))
    panel.show_values(device_values())
    panel.save_button.click()
    assert len(load_user_presets(tmp_path)[0]) == 1


def test_delete_failure_is_reported(qtbot, tmp_path):
    save_user_preset("Mine", 0.0, (0.0,) * 10, tmp_path)
    panel, _ = make(qtbot, tmp_path)
    messages = []
    panel.message.connect(messages.append)
    panel.presets.setCurrentIndex(6)
    panel.presets.currentData().path.unlink()
    panel.presets.currentData().path.mkdir()
    panel.delete_button.click()
    assert "Could not delete" in messages[0]


def test_save_with_a_bad_name_says_why(qtbot, tmp_path):
    panel, controller = make(qtbot, tmp_path, ask_name=lambda: "Metal")
    messages = []
    panel.message.connect(messages.append)
    panel.show_values(device_values())
    panel.save_button.click()
    assert messages and "built-in" in messages[0]


def test_delete_only_for_user_presets(qtbot, tmp_path):
    save_user_preset("Mine", 0.0, (0.0,) * 10, tmp_path)
    panel, _ = make(qtbot, tmp_path)
    panel.presets.setCurrentIndex(0)  # Flat
    assert not panel.delete_button.isEnabled()
    panel.presets.setCurrentIndex(6)  # Mine
    assert panel.delete_button.isEnabled()
    panel.delete_button.click()
    assert panel.presets.count() == 6


def test_effect_card(qtbot):
    controller = FakeController()
    card = EffectCard("bass", ["bass_level"], controller)
    qtbot.addWidget(card)
    assert set(card.controls) == {"bass", "bass_level"}
    card.controls["bass"].set_value(0.0)
    card.controls["bass"].click()
    assert controller.calls == [("set_feature", "bass", 1.0)]


def test_effect_card_uses_stacked_sliders(qtbot):
    from PySide6.QtWidgets import QVBoxLayout

    card = EffectCard("surround", ["surround_level", "surround_distance"], FakeController())
    qtbot.addWidget(card)
    assert isinstance(card.controls["surround_distance"].layout(), QVBoxLayout)


def test_smart_volume_hint(qtbot, tmp_path):
    panel, _ = make(qtbot, tmp_path)
    panel.show_values(device_values(smart_volume=1.0))
    assert not panel.smart_volume_hint.isHidden()
    assert "Smart Volume" in panel.smart_volume_hint.text()
    panel.show_values(device_values(smart_volume=0.0))
    assert panel.smart_volume_hint.isHidden()


def test_autoeq_button_asks_for_the_dialog(qtbot, tmp_path):
    panel, _ = make(qtbot, tmp_path)
    asked = []
    panel.autoeq_requested.connect(lambda: asked.append(True))
    panel.autoeq_button.click()
    assert asked == [True]
