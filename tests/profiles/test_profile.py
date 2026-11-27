import json

import pytest

from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.profiles.profile import (
    Profile,
    ProfileFileError,
    differences,
    from_state,
    load,
    save,
)
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus

RANGES = {key: (-64.0, 9.0) for key in ("monitor_line_in_volume", "monitor_mic_volume", "monitor_spdif_volume")}
RANGES |= {key: (-48.0, 9.0) for key in ("record_line_in_volume", "record_mic_volume", "record_spdif_volume", "record_what_u_hear_volume")}


def device_state(scout=False, sbx=True):
    state = DeviceState(values={key: 0.0 for key in FEATURES}, output=0x02, dac_filter=0x01)
    state.status = GlobalStatus(sbx=sbx, scout=scout, noise_reduction=True)
    state.values["bass"] = 1.0
    state.values["eq_62hz"] = 3.0
    state.values["noise_reduction_level"] = 0.25
    state.values["surround_distance"] = 100.0  # the device never reports 0 (its range is 10..300)
    return state


def mixer_values():
    values = {}
    for key in RANGES:
        values[key] = -10.0
        values[key.replace("_volume", "_switch")] = True
    values["capture_source"] = 0
    values["speaker_volume"] = -31.0
    values["speaker_switch"] = True
    values["clock_source"] = 0
    return values


def test_from_state_save_and_load_round_trip(tmp_path):
    profile = from_state(device_state(), mixer_values())
    path = tmp_path / "p.json"
    save(profile, path, RANGES)
    loaded = load(path, RANGES)
    assert set(loaded.values) == set(profile.values)
    assert differences(loaded, profile) == {}  # mixer fractions may differ in the last float bit
    assert loaded.warnings == ()


def test_saved_file_uses_reference_ids_and_scales(tmp_path):
    path = tmp_path / "p.json"
    save(from_state(device_state(), mixer_values()), path, RANGES)
    data = {item["id"]: item["value"] for item in json.loads(path.read_text())["features"]}
    assert data["BassToggle"] == 1.0
    assert data["Eq62Hz"] == 3.0
    assert data["VoiceClarityNoiseReduction"] == 0.5  # doubled
    assert data["DacFilter"] == 0.0  # code 1 - 1
    assert data["SbxMaster"] == 1.0
    assert data["MonitorMicVolume"] == pytest.approx((-10.0 + 64.0) / 73.0)
    assert not {"Output", "SpeakerVolume", "SpeakerSwitch"} & set(data)


def test_saving_while_scout_is_on_is_refused(tmp_path):
    with pytest.raises(ProfileFileError, match="Scout"):
        from_state(device_state(scout=True), mixer_values())


def test_saving_with_sbx_off_notes_it():
    assert any("SBX" in note for note in from_state(device_state(sbx=False), mixer_values()).warnings)


def write(tmp_path, features):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"features": features}))
    return path


def test_unknown_unsupported_null_and_bad_entries_are_skipped_with_warnings(tmp_path):
    path = write(
        tmp_path,
        [
            {"id": "Eq62Hz", "value": 2.0},
            {"id": "SomethingNew", "value": 1.0},
            {"id": "MicBoost", "value": 1.0},
            {"id": "Output", "value": 1.0},
            {"id": "BassLevel", "value": None},
            {"id": "Eq31Hz", "value": 40.0},
        ],
    )
    profile = load(path, RANGES)
    assert profile.values == {"eq_62hz": 2.0}
    assert len(profile.warnings) == 4  # unknown, unsupported, out of range, never stored; null is silent


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        '{"features": {}}',
        '{"features": [{"id": 5, "value": 1.0}]}',
        '{"features": [{"id": "Eq62Hz", "value": "loud"}]}',
        '{"features": [{"value": 1.0}]}',
    ],
)
def test_malformed_files_are_rejected(tmp_path, content):
    path = tmp_path / "p.json"
    path.write_text(content)
    with pytest.raises(ProfileFileError):
        load(path, RANGES)


def test_huge_files_are_rejected(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(" " * 2_000_000)
    with pytest.raises(ProfileFileError, match="large"):
        load(path, RANGES)


def test_differences_only_lists_what_differs():
    current = from_state(device_state(), mixer_values())
    wanted = Profile({**current.values, "eq_62hz": -2.0, "record_mic_switch": False}, ())
    assert differences(wanted, current) == {"eq_62hz": -2.0, "record_mic_switch": False}


def test_differences_ignore_tiny_float_noise():
    current = from_state(device_state(), mixer_values())
    wanted = Profile({**current.values, "eq_62hz": 3.0000001}, ())
    assert differences(wanted, current) == {}
