from linuxblaster_control.profiles.profile import Profile
from linuxblaster_control.tools.profile import describe_differences


def test_describe_differences():
    lines = describe_differences({"eq_62hz": -2.0, "record_mic_switch": False})
    assert lines == ["eq_62hz -> -2", "record_mic_switch -> off"]


def test_no_differences():
    assert describe_differences({}) == ["The device already matches the profile."]
