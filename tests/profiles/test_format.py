import math

import pytest

from linuxblaster_control.profiles.format import (
    BY_FILE_ID,
    BY_KEY,
    NEVER_STORED,
    UNSUPPORTED,
    Target,
    from_file,
    to_file,
)

RANGES = {"monitor_line_in_volume": (-64.0, 9.0), "record_mic_volume": (-48.0, 9.0)}


def test_table_is_consistent():
    assert len(BY_FILE_ID) == len(BY_KEY)
    assert BY_FILE_ID["Eq62Hz"].key == "eq_62hz"
    assert BY_KEY["noise_reduction_level"].file_id == "VoiceClarityNoiseReduction"
    assert BY_FILE_ID["SbxMaster"].target is Target.STATUS
    assert BY_FILE_ID["CaptureSource"].target is Target.MIXER
    assert not (set(BY_FILE_ID) & (UNSUPPORTED | NEVER_STORED))


def test_identity_values():
    assert to_file(BY_KEY["eq_62hz"], 3.0, RANGES) == 3.0
    assert from_file(BY_KEY["eq_62hz"], 3.0, RANGES) == 3.0


def test_noise_reduction_level_is_doubled_in_the_file():
    entry = BY_KEY["noise_reduction_level"]
    assert to_file(entry, 0.25, RANGES) == 0.5
    assert from_file(entry, 0.5, RANGES) == 0.25


def test_dac_filter_is_code_minus_one():
    entry = BY_KEY["dac_filter"]
    assert to_file(entry, 0x04, RANGES) == 3.0
    assert from_file(entry, 3.0, RANGES) == 0x04


def test_mixer_volume_is_a_fraction_of_the_range():
    entry = BY_KEY["monitor_line_in_volume"]
    assert to_file(entry, 9.0, RANGES) == 1.0
    assert to_file(entry, -64.0, RANGES) == 0.0
    assert from_file(entry, 0.5, RANGES) == pytest.approx(-27.5)


def test_mixer_switch_and_choice():
    assert to_file(BY_KEY["record_mic_switch"], True, RANGES) == 1.0
    assert from_file(BY_KEY["record_mic_switch"], 0.0, RANGES) is False
    assert from_file(BY_KEY["capture_source"], 1.0, RANGES) == 1


def test_sbx_and_scout():
    assert from_file(BY_KEY["sbx"], 1.0, RANGES) is True
    assert to_file(BY_KEY["scout"], False, RANGES) == 0.0


@pytest.mark.parametrize(
    "key, value",
    [
        ("eq_62hz", 13.0),
        ("eq", 0.5),  # a switch must be 0 or 1
        ("dac_filter", 2.0),  # code 3 (NOS) is not supported
        ("dac_filter", 1.5),
        ("monitor_line_in_volume", 1.2),
        ("capture_source", 4.0),
        ("capture_source", 1.5),
        ("sbx", 2.0),
        ("noise_reduction_level", 2.5),  # device value 1.25 > 1
    ],
)
def test_out_of_range_values_are_refused(key, value):
    with pytest.raises(ValueError):
        from_file(BY_KEY[key], value, RANGES)


def test_huge_integer_is_not_a_number():
    with pytest.raises(ValueError, match="not a number"):
        from_file(BY_KEY["eq_62hz"], 10**400, RANGES)


def test_bass_level_negative_zero_has_positive_sign():
    value = from_file(BY_KEY["bass_level"], -0.0, RANGES)
    assert value == 0.0 and math.copysign(1, value) == 1


def test_fraction_with_an_empty_range_is_refused():
    with pytest.raises(ValueError):
        to_file(BY_KEY["monitor_line_in_volume"], 0.0, {"monitor_line_in_volume": (5.0, 5.0)})


def test_nos_filter_message():
    with pytest.raises(ValueError, match="NOS filter is not supported"):
        from_file(BY_KEY["dac_filter"], 2.0, RANGES)
