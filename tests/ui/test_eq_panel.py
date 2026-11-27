from linuxblaster_control.eq.presets import BUILT_IN, preset_changes, save_user_preset
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.ui.effect_card import EffectCard
from linuxblaster_control.ui.eq_panel import CUSTOM, EqPanel

from tests.ui.test_panes import FakeController

METAL = next(preset for preset in BUILT_IN if preset.name == "Metal")


def device_values(**changes):
    values = {key: 0.0 for key in FEATURES}
    values.update(changes)
    return values


def make(qtbot, tmp_path, ask_name=lambda: None):
    controller = FakeController()
    panel = EqPanel(controller, presets_dir=tmp_path, ask_name=ask_name)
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
