import json

import pytest

from linuxblaster_control.eq.presets import (
    BUILT_IN,
    EqPreset,
    PresetError,
    current_preset,
    delete_user_preset,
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
    delete_user_preset("My Metal", tmp_path)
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
