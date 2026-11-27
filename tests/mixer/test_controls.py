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


def test_clock_source_is_direct_mode():
    # "Stereo Direct" made the Scout LED blink (Direct Mode), docs/protocol.md
    assert MIXER_CONTROLS["clock_source"].status is Status.VERIFIED
    assert MIXER_CONTROLS["clock_source"].label == "Direct Mode"


def test_every_volume_has_a_switch():
    for key, control in MIXER_CONTROLS.items():
        if control.kind is MixerKind.VOLUME:
            assert key.removesuffix("_volume") + "_switch" in MIXER_CONTROLS


def test_static_facts_for_the_ui():
    assert MIXER_CONTROLS["speaker_volume"].volume_range == (-64.0, 0.0)
    assert MIXER_CONTROLS["monitor_mic_volume"].volume_range == (-64.0, 9.0)
    assert MIXER_CONTROLS["record_mic_volume"].volume_range == (-48.0, 9.0)
    assert MIXER_CONTROLS["capture_source"].items == ("Line In", "External Mic", "S/PDIF In", "What U Hear")
    assert MIXER_CONTROLS["clock_source"].items == ("DSP Clock", "Stereo Direct")
    assert MIXER_CONTROLS["speaker_switch"].volume_range is None
