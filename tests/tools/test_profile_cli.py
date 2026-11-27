import pytest

from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.profiles.profile import Profile
from linuxblaster_control.tools.profile import describe_differences


def test_describe_differences():
    lines = describe_differences({"eq_62hz": -2.0, "record_mic_switch": False})
    assert lines == ["eq_62hz -> -2", "record_mic_switch -> off"]


def test_no_differences():
    assert describe_differences({}) == ["The device already matches the profile."]


def test_main_reports_a_bad_profile_file_without_a_traceback(monkeypatch, tmp_path):
    from linuxblaster_control.device.state import DeviceState
    from linuxblaster_control.tools import profile as tool

    class FakeMixer:
        values = {}
        closed = False

        def volume_range(self, key):
            return (-64.0, 9.0)

        def close(self):
            self.closed = True

    mixer = FakeMixer()
    state = DeviceState(values={})
    state.status = GlobalStatus(sbx=True, scout=False, noise_reduction=True)
    monkeypatch.setattr(tool, "_read_current", lambda: (state, mixer))
    bad = tmp_path / "bad.json"
    bad.write_text("not json")
    with pytest.raises(SystemExit, match="bad.json"):
        tool.main(["diff", str(bad)])
    assert mixer.closed
