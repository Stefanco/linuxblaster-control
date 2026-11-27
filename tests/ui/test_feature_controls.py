from linuxblaster_control.ui.controls import ChoiceBox, SwitchButton, ValueSlider
from linuxblaster_control.ui.feature_controls import decibels, feature_control, mixer_control, percent


def test_formats():
    assert percent(0.12) == "12 %"
    assert decibels(-3.0) == "-3.0 dB"
    assert decibels(2.5) == "+2.5 dB"


def test_feature_controls(qtbot):
    bass = feature_control("bass")
    level = feature_control("bass_level")
    band = feature_control("eq_62hz")
    for control in (bass, level, band):
        qtbot.addWidget(control)
    assert isinstance(bass, SwitchButton)
    assert isinstance(level, ValueSlider) and level.slider.maximum() == 100
    assert isinstance(band, ValueSlider) and band.slider.maximum() == 48  # -12..12 in 0.5 dB


def test_experimental_features_say_so(qtbot):
    control = feature_control("smart_volume")
    qtbot.addWidget(control)
    assert "experimental" in control.text()
    assert control.toolTip()


def test_mixer_controls(qtbot):
    volume = mixer_control("record_mic_volume")
    switch = mixer_control("record_mic_switch")
    source = mixer_control("capture_source")
    for control in (volume, switch, source):
        qtbot.addWidget(control)
    assert isinstance(volume, ValueSlider) and volume.slider.maximum() == 57  # -48..9 in 1 dB steps
    assert isinstance(switch, SwitchButton)
    assert isinstance(source, ChoiceBox) and source.combo.count() == 4


def test_mixer_sliders_use_the_steps_of_the_device(qtbot):
    speaker = mixer_control("speaker_volume")
    monitor = mixer_control("monitor_mic_volume")
    for control in (speaker, monitor):
        qtbot.addWidget(control)
    assert speaker.slider.maximum() == 128  # -64..0 in 0.5 dB
    assert monitor.slider.maximum() == 146  # -64..+9 in 0.5 dB
