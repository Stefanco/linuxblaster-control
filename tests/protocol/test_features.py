import math

import pytest

from linuxblaster_control.protocol.commands import DAC_FILTERS, OUTPUT_HEADPHONES, OUTPUT_SPEAKERS
from linuxblaster_control.protocol.features import (
    CHOICES,
    FEATURES,
    FEATURES_BY_PARAM,
    Kind,
    Status,
    _by_key,
)
from linuxblaster_control.protocol.params import Param


def test_table_size_and_unique_addresses():
    assert len(FEATURES) == 25
    assert len(FEATURES_BY_PARAM) == 25


def test_verified_effect_addresses():
    assert FEATURES["surround"].param == Param(0x96, 0x00)
    assert FEATURES["dialog_plus"].param == Param(0x96, 0x02)
    assert FEATURES["crystalizer"].param == Param(0x96, 0x07)
    assert FEATURES["bass"].param == Param(0x96, 0x18)
    assert FEATURES["bass_level"].param == Param(0x96, 0x19)
    assert FEATURES["eq"].param == Param(0x96, 0x09)
    assert FEATURES["noise_reduction"].param == Param(0x95, 0x04)


def test_eq_bands():
    bands = [feature for feature in FEATURES.values() if feature.key.startswith("eq_") and feature.kind is Kind.DECIBEL and feature.key != "eq_preamp"]
    assert [band.param for band in bands] == [Param(0x96, 0x0B + i) for i in range(10)]
    assert FEATURES["eq_62hz"].param == Param(0x96, 0x0C)
    assert FEATURES["eq_62hz"].status is Status.VERIFIED
    assert FEATURES["eq_1khz"].status is Status.EXPERIMENTAL
    assert all((band.minimum, band.maximum, band.step) == (-12.0, 12.0, 0.5) for band in bands)


def test_preamp_range():
    preamp = FEATURES["eq_preamp"]
    assert (preamp.minimum, preamp.maximum, preamp.step) == (-6.0, 6.0, 0.5)


def test_unconfirmed_meanings_are_experimental():
    for key in ["smart_volume", "smart_volume_level", "eq_preamp", "surround_distance"]:
        assert FEATURES[key].status is Status.EXPERIMENTAL


def test_switches():
    for feature in FEATURES.values():
        if feature.kind is Kind.SWITCH:
            assert (feature.minimum, feature.maximum) == (0.0, 1.0)


def test_clamp():
    assert FEATURES["eq_62hz"].clamp(20.0) == 12.0
    assert FEATURES["eq_62hz"].clamp(-20.0) == -12.0
    assert FEATURES["bass_level"].clamp(0.4) == 0.4


def test_choices():
    assert CHOICES["output"].options == {OUTPUT_SPEAKERS: "Speakers", OUTPUT_HEADPHONES: "Headphones"}
    assert CHOICES["dac_filter"].options == DAC_FILTERS


def test_duplicate_keys_are_refused():
    feature = FEATURES["bass"]
    with pytest.raises(ValueError, match="duplicate"):
        _by_key([feature, feature])


def test_clamp_refuses_values_that_are_not_finite():
    for value in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            FEATURES["bass_level"].clamp(value)
