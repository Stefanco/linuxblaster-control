from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.profiles.profile import Profile, save
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.profile_actions import VOLUME_RANGES
from linuxblaster_control.ui.startup import StartupProfile

from tests.ui.test_panes import FakeController


def state(connection=Connection.CONNECTED):
    values = {key: 0.0 for key in FEATURES}
    values["surround_distance"] = 80.0
    return DeviceState(connection, values, GlobalStatus(sbx=True, scout=False, noise_reduction=True), 0x02, 0x01)


def make(tmp_path, values):
    path = tmp_path / "start.json"
    save(Profile(values, ()), path, VOLUME_RANGES)
    controller, messages = FakeController(), []
    return StartupProfile(path, controller, messages.extend), controller, messages


def test_applies_only_what_differs_once(tmp_path):
    startup, controller, messages = make(tmp_path, {"bass": 1.0, "eq_62hz": 0.0})
    startup.on_device_state(frozenset(FEATURES), state())
    startup.on_device_state(frozenset(FEATURES), state())
    assert controller.calls == [("apply_changes", {"bass": 1.0})]
    assert any("start.json" in message for message in messages)


def test_waits_for_the_connection(tmp_path):
    startup, controller, _ = make(tmp_path, {"bass": 1.0})
    startup.on_device_state(frozenset(FEATURES), state(Connection.NOT_FOUND))
    assert controller.calls == []


def test_mixer_part_when_the_mixer_appears(tmp_path):
    startup, controller, _ = make(tmp_path, {"capture_source": 1})
    startup.on_mixer_values(frozenset({"capture_source"}), {"capture_source": 0})
    assert controller.calls == [("apply_changes", {"capture_source": 1})]


def test_nothing_to_do_says_so(tmp_path):
    startup, controller, messages = make(tmp_path, {"bass": 0.0})
    startup.on_device_state(frozenset(FEATURES), state())
    assert controller.calls == []
    assert any("already matches" in message for message in messages)


def test_a_broken_file_is_reported(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("nope")
    controller, messages = FakeController(), []
    startup = StartupProfile(path, controller, messages.extend)
    startup.on_device_state(frozenset(FEATURES), state())
    assert controller.calls == [] and "broken.json" in messages[0]
