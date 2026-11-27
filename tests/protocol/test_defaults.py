from linuxblaster_control.protocol.defaults import RESET_CHANGES
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import SBX, write_order


def test_every_feature_has_a_default_within_its_range():
    for key, feature in FEATURES.items():
        assert key in RESET_CHANGES
        assert feature.minimum <= RESET_CHANGES[key] <= feature.maximum


def test_reset_switches_sbx_off_last():
    assert write_order(RESET_CHANGES)[-1] == (SBX, 0.0)


def test_recorded_defaults():
    assert RESET_CHANGES["surround_level"] == 0.12
    assert RESET_CHANGES["surround_distance"] == 80.0
    assert RESET_CHANGES["eq"] == 0.0
    assert RESET_CHANGES["eq_62hz"] == 0.0
