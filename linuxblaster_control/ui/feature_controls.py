"""Build the right control for a device feature or a mixer control."""

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.features import FEATURES, Kind, Status
from linuxblaster_control.ui.controls import ChoiceBox, SwitchButton, ValueSlider

EXPERIMENTAL_TIP = "The meaning of this setting is not confirmed yet."
LEVEL_STEP = 0.01  # the device takes any level 0..1; whole percents are enough


def percent(value: float) -> str:
    return f"{round(value * 100)} %"


def decibels(value: float) -> str:
    return f"{value:+.1f} dB"


def plain(value: float) -> str:
    return f"{value:g}"


def feature_control(key: str, stacked: bool = False):
    feature = FEATURES[key]
    experimental = feature.status is Status.EXPERIMENTAL
    label = feature.label + (" (experimental)" if experimental else "")
    if feature.kind is Kind.SWITCH:
        control = SwitchButton(label)
    elif feature.kind is Kind.LEVEL:
        control = ValueSlider(label, 0.0, 1.0, LEVEL_STEP, percent, stacked=stacked)
    elif feature.kind is Kind.DECIBEL:
        control = ValueSlider(label, feature.minimum, feature.maximum, feature.step, decibels, stacked=stacked)
    else:
        control = ValueSlider(label, feature.minimum, feature.maximum, feature.step, plain, stacked=stacked)
    if experimental:
        control.setToolTip(EXPERIMENTAL_TIP)
    return control


def mixer_control(key: str):
    control = MIXER_CONTROLS[key]
    if control.kind is MixerKind.SWITCH:
        return SwitchButton(control.label)
    if control.kind is MixerKind.CHOICE:
        return ChoiceBox(control.label, dict(enumerate(control.items)))
    low, high = control.volume_range
    return ValueSlider(control.label + " volume", low, high, control.volume_step, decibels)
