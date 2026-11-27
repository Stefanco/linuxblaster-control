import json

import pytest

from linuxblaster_control.eq.presets import (
    BUILT_IN,
    EqPreset,
    PresetError,
    current_preset,
    delete_user_preset,
    find_user_preset,
    load_user_presets,
    preset_changes,
    save_user_preset,
)
from linuxblaster_control.protocol.rules import write_order

METAL = next(preset for preset in BUILT_IN if preset.name == "Metal")


def test_built_ins():
    assert [preset.name for preset in BUILT_IN] == ["Flat", "Rock", "Alternative", "Punk", "Metal", "Loudness"]
    # Stronger after the first live test (user couldn't hear the ±4 dB versions).
    assert METAL.gains == (6.0, 6.0, 3.0, -2.0, -4.0, -2.0, 2.0, 5.0, 5.0, 3.0)
    assert METAL.preamp == -6.0
    for preset in BUILT_IN:
        assert preset.built_in
        assert preset.preamp == -max(0.0, *preset.gains)  # nothing clips


def test_changes_set_everything_and_switch_the_eq_on_last():
    changes = preset_changes(METAL)
    assert changes["eq_preamp"] == -6.0
    assert changes["eq_31hz"] == 6.0
    assert write_order(changes)[-1] == ("eq", 1.0)


def test_save_load_delete_round_trip(tmp_path):
    saved = save_user_preset("My Metal", -4.0, (4.5,) + (0.0,) * 9, tmp_path)
    assert saved == EqPreset("My Metal", -4.0, (4.5,) + (0.0,) * 9, built_in=False)
    presets, warnings = load_user_presets(tmp_path)
    assert presets == [saved] and warnings == []
    delete_user_preset(presets[0])
    assert load_user_presets(tmp_path) == ([], [])


def test_file_names_do_not_come_from_the_name(tmp_path):
    save_user_preset("../../evil", 0.0, (0.0,) * 10, tmp_path)
    assert [path.parent for path in tmp_path.iterdir()] == [tmp_path]


@pytest.mark.parametrize(
    "name, preamp, gains, message",
    [
        ("", 0.0, (0.0,) * 10, "name"),
        ("x" * 41, 0.0, (0.0,) * 10, "name"),
        ("bad\x07name", 0.0, (0.0,) * 10, "name"),
        ("line\u2028break", 0.0, (0.0,) * 10, "name"),
        ("para\u2029graph", 0.0, (0.0,) * 10, "name"),
        ("tab\there", 0.0, (0.0,) * 10, "name"),
        ("metal", 0.0, (0.0,) * 10, "built-in"),
        ("ok", -7.0, (0.0,) * 10, "Preamp"),
        ("ok", 0.0, (13.0,) + (0.0,) * 9, "31 Hz"),
        ("ok", 0.0, (0.25,) + (0.0,) * 9, "0.5 dB"),
        ("ok", 0.0, (0.0,) * 9, "10"),
    ],
)
def test_invalid_presets_are_refused(tmp_path, name, preamp, gains, message):
    with pytest.raises(PresetError, match=message):
        save_user_preset(name, preamp, gains, tmp_path)


def test_broken_files_are_skipped_with_a_warning(tmp_path):
    (tmp_path / "a.json").write_text("not json")
    (tmp_path / "b.json").write_text(json.dumps({"name": "x", "preamp": 0, "gains": [99] * 10}))
    presets, warnings = load_user_presets(tmp_path)
    assert presets == [] and len(warnings) == 2


def test_missing_folder_means_no_user_presets(tmp_path):
    assert load_user_presets(tmp_path / "missing") == ([], [])


def test_current_preset():
    values = {"eq": 1.0, **preset_changes(METAL)}
    assert current_preset(values, BUILT_IN) == METAL
    assert current_preset({**values, "eq_62hz": 0.0}, BUILT_IN) is None
    assert current_preset({**values, "eq": 0.0}, BUILT_IN) is None


def test_a_huge_number_is_a_skipped_file_not_a_crash(tmp_path):
    (tmp_path / "huge.json").write_text('{"name": "x", "preamp": 1' + "0" * 400 + ', "gains": [0,0,0,0,0,0,0,0,0,0]}')
    presets, warnings = load_user_presets(tmp_path)
    assert presets == [] and len(warnings) == 1 and "huge.json" in warnings[0]


def test_saving_a_huge_number_is_refused(tmp_path):
    with pytest.raises(PresetError, match="too large"):
        save_user_preset("ok", 10**400, (0.0,) * 10, tmp_path)


def test_non_regular_files_are_skipped_with_a_warning(tmp_path):
    (tmp_path / "folder.json").mkdir()
    presets, warnings = load_user_presets(tmp_path)
    assert presets == [] and "folder.json" in warnings[0]


def test_names_differing_in_case_are_the_same_preset(tmp_path):
    save_user_preset("My Metal", 0.0, (0.0,) * 10, tmp_path)
    save_user_preset("my metal", -1.0, (0.0,) * 10, tmp_path)
    presets, _ = load_user_presets(tmp_path)
    assert [(preset.name, preset.preamp) for preset in presets] == [("my metal", -1.0)]
    assert find_user_preset("MY METAL", presets) == presets[0]
    assert find_user_preset("other", presets) is None


def test_delete_uses_the_file_the_preset_came_from(tmp_path):
    (tmp_path / "renamed-by-hand.json").write_text(json.dumps({"name": "Odd", "preamp": 0, "gains": [0] * 10}))
    presets, _ = load_user_presets(tmp_path)
    assert presets[0].path == tmp_path / "renamed-by-hand.json"
    delete_user_preset(presets[0])
    assert list(tmp_path.iterdir()) == []


def test_delete_without_a_file_is_an_error():
    with pytest.raises(PresetError, match="not saved"):
        delete_user_preset(EqPreset("x", 0.0, (0.0,) * 10))


def test_delete_failure_is_a_preset_error(tmp_path):
    folder = tmp_path / "x.json"
    folder.mkdir()
    with pytest.raises(PresetError, match="Could not delete"):
        delete_user_preset(EqPreset("x", 0.0, (0.0,) * 10, path=folder))
