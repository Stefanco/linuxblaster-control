import json

from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.profile_actions import load_profile, save_profile

from tests.ui.test_panes import FakeController


def device_state(scout=False):
    values = {key: 0.0 for key in FEATURES}
    values["surround_distance"] = 80.0
    values["bass"] = 1.0
    return DeviceState(Connection.CONNECTED, values, GlobalStatus(sbx=True, scout=scout, noise_reduction=True), 0x02, 0x01)


def mixer_values():
    values = {}
    for key, control in MIXER_CONTROLS.items():
        values[key] = -10.0 if control.kind is MixerKind.VOLUME else (True if control.kind is MixerKind.SWITCH else 0)
    return values


def test_save_writes_a_profile_and_remembers_it(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "mine.json"
    messages = save_profile(device_state(), mixer_values(), path)
    data = {item["id"]: item["value"] for item in json.loads(path.read_text())["features"]}
    assert data["BassToggle"] == 1.0
    assert any("Saved" in message for message in messages)
    assert (tmp_path / "linuxblaster" / "last_profile").read_text() == str(path.resolve())


def test_save_refused_while_scout_is_on(tmp_path):
    messages = save_profile(device_state(scout=True), mixer_values(), tmp_path / "x.json")
    assert any("Scout" in message for message in messages)
    assert not (tmp_path / "x.json").exists()


def test_load_applies_the_values(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "mine.json"
    save_profile(device_state(), mixer_values(), path)
    controller = FakeController()
    messages = load_profile(path, controller, scout=False)
    (name, changes), = controller.calls
    assert name == "apply_changes" and changes["bass"] == 1.0
    assert any("Loaded" in message for message in messages)


def test_load_of_a_bad_file_says_why(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("not json")
    controller = FakeController()
    messages = load_profile(path, controller, scout=False)
    assert controller.calls == []
    assert messages and "bad.json" in messages[0]


def test_load_in_scout_mode_still_loads_but_says_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "mine.json"
    save_profile(device_state(), mixer_values(), path)
    controller = FakeController()
    messages = load_profile(path, controller, scout=True)
    assert controller.calls
    assert "Scout Mode is on: switch SBX on or press the Scout button for the SBX/EQ settings to take effect." in messages


def test_save_succeeds_even_if_remembering_it_fails(tmp_path, monkeypatch):
    def fail(path):
        raise OSError("read-only")

    monkeypatch.setattr("linuxblaster_control.ui.profile_actions.remember_last_profile", fail)
    path = tmp_path / "mine.json"
    messages = save_profile(device_state(), mixer_values(), path)
    assert path.exists()
    assert messages[0].startswith("Saved")


def test_save_with_missing_values_still_writes_and_notes_it(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "partial.json"
    messages = save_profile(device_state(), {}, path)
    assert path.exists()
    assert any("could not be read" in message for message in messages)
