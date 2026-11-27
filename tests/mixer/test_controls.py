from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.features import Status


def test_table():
    assert len(MIXER_CONTROLS) == 18
    assert MIXER_CONTROLS["speaker_volume"].element == "Speaker"
    assert MIXER_CONTROLS["speaker_volume"].capture is False
    assert MIXER_CONTROLS["record_mic_volume"].element == "External Mic"
    assert MIXER_CONTROLS["record_mic_volume"].capture is True
    assert MIXER_CONTROLS["capture_source"].element == "PCM Capture Source"
    assert MIXER_CONTROLS["capture_source"].kind is MixerKind.CHOICE


def test_clock_source_meaning_is_unconfirmed():
    assert MIXER_CONTROLS["clock_source"].status is Status.EXPERIMENTAL


def test_every_volume_has_a_switch():
    for key, control in MIXER_CONTROLS.items():
        if control.kind is MixerKind.VOLUME:
            assert key.removesuffix("_volume") + "_switch" in MIXER_CONTROLS
