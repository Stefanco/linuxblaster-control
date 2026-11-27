from linuxblaster_control.mixer.mixer import Mixer
from linuxblaster_control.tools.mixer import VERIFY_TARGETS, describe, verify

from tests.mixer.fake_backend import FakeBackend


def make_mixer():
    mixer = Mixer(FakeBackend())
    mixer.read_all()
    return mixer


def test_describe():
    lines = [" ".join(line.split()) for line in describe(make_mixer())]  # ignore column padding
    assert "speaker_volume 0 dB" in lines
    assert "speaker_switch on" in lines
    assert "capture_source Line In" in lines


def test_verify_writes_reads_back_and_restores():
    mixer = make_mixer()
    lines = []
    assert verify(mixer, "capture_source", lines.append) == "ok"
    assert mixer.values["capture_source"] == 0
    assert "write External Mic -> read External Mic  ok" in lines
    assert lines[-1] == "restored: Line In"


def test_verify_targets_are_harmless_ones():
    assert set(VERIFY_TARGETS) == {"capture_source", "monitor_mic_switch", "clock_source"}


def test_verify_can_hold_each_value(monkeypatch):
    slept = []
    monkeypatch.setattr("linuxblaster_control.tools.mixer.time.sleep", slept.append)
    verify(make_mixer(), "monitor_mic_switch", lambda line: None, hold=5.0)
    assert slept == [5.0, 5.0]


def test_verify_does_not_sleep_without_hold(monkeypatch):
    slept = []
    monkeypatch.setattr("linuxblaster_control.tools.mixer.time.sleep", slept.append)
    verify(make_mixer(), "monitor_mic_switch", lambda line: None)
    assert slept == []
