from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.profiles.profile import Profile
from linuxblaster_control.profiles.sync import device_changes, mixer_changes, scout_note
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus


def state(scout=False):
    values = {key: 0.0 for key in FEATURES}
    values["surround_distance"] = 80.0
    return DeviceState(Connection.CONNECTED, values, GlobalStatus(sbx=True, scout=scout, noise_reduction=True), 0x02, 0x01)


def test_device_changes_only_list_what_differs():
    profile = Profile({"bass": 1.0, "eq_62hz": 0.0, "sbx": True, "dac_filter": 4, "capture_source": 1}, ())
    assert device_changes(profile, state()) == {"bass": 1.0, "dac_filter": 4}


def test_scout_is_never_a_device_change():
    assert device_changes(Profile({"scout": True}, ()), state()) == {}


def test_mixer_changes_only_list_what_differs():
    profile = Profile({"capture_source": 1, "record_mic_volume": -10.0, "bass": 1.0}, ())
    assert mixer_changes(profile, {"capture_source": 0, "record_mic_volume": -10.0}) == {"capture_source": 1}


def test_scout_note():
    assert scout_note(Profile({"scout": True}, ()), state(scout=False), {})
    assert scout_note(Profile({"scout": False}, ()), state(scout=False), {}) is None
    assert scout_note(Profile({}, ()), state(scout=True), {}) is None


def test_no_scout_note_when_switching_sbx_on_ends_scout():
    profile = Profile({"sbx": True, "scout": False}, ())
    assert scout_note(profile, state(scout=True), {"sbx": True}) is None
    assert scout_note(profile, state(scout=True), {})  # SBX not written: Scout stays on


def test_everything_is_written_while_the_reads_are_not_the_users_values():
    # While SBX is off (switches read 0) or Scout is on (reads show the Scout
    # preset), the reads can't be compared, so the whole device part is written.
    profile = Profile({"bass": 0.0, "sbx": True, "capture_source": 1}, ())
    sbx_off = state()
    sbx_off.status = GlobalStatus(sbx=False, scout=False, noise_reduction=True)
    assert device_changes(profile, sbx_off) == {"bass": 0.0, "sbx": True}
    assert device_changes(profile, state(scout=True)) == {"bass": 0.0, "sbx": True}
